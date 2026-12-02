"""Cadena de upcasters: convierte en memoria un ítem antiguo al modelo actual (ADR 0006).

Cada contexto construye la suya en su `infraestructura/`, con su `tipoEntidad`, su versión
actual y un paso por versión (`pasos[n]` convierte vn → vn+1). No hay registro global.

Trabaja con diccionarios ya deserializados (sin tipos de DynamoDB): no importa nada de AWS.
Los mensajes de error no incluyen el contenido del ítem, que puede acabar en los logs.
"""

import copy
from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

Upcaster = Callable[[dict[str, Any]], dict[str, Any]]
"""Un paso vn → vn+1. Puede modificar el diccionario que recibe: es una copia."""


class ErrorDeUpcasters(Exception):
    """Base de los errores de versionado de ítems."""


class VersionDeEsquemaInvalida(ErrorDeUpcasters):
    """El ítem no tiene `schemaVersion`, o no es un entero mayor o igual que 1."""


class VersionDeEsquemaFutura(ErrorDeUpcasters):
    """El ítem lo escribió un código más nuevo: no se rebaja ni se sobrescribe."""


class TipoDeEntidadInesperado(ErrorDeUpcasters):
    """El ítem no es del `tipoEntidad` de esta cadena."""


class CadenaDeUpcastersIncompleta(ErrorDeUpcasters):
    """La cadena está mal configurada: faltan o sobran pasos, o la versión actual es < 1."""


class CadenaDeUpcasters:
    """Lleva los ítems de un `tipoEntidad` desde su `schemaVersion` hasta la actual."""

    def __init__(
        self, tipo_entidad: str, version_actual: int, pasos: Mapping[int, Upcaster]
    ) -> None:
        if version_actual < 1:
            raise CadenaDeUpcastersIncompleta(
                f"{tipo_entidad}: la versión actual debe ser 1 o mayor, no {version_actual}."
            )
        # Se valida aquí para que una cadena mal hecha falle al arrancar la Lambda,
        # no meses después con el primer ítem antiguo.
        esperados = set(range(1, version_actual))
        if set(pasos) != esperados:
            faltan = sorted(esperados - set(pasos))
            sobran = sorted(set(pasos) - esperados)
            raise CadenaDeUpcastersIncompleta(
                f"{tipo_entidad} v{version_actual}: faltan los pasos {faltan}, "
                f"sobran los pasos {sobran} (pasos[n] convierte vn en vn+1)."
            )
        self._tipo_entidad = tipo_entidad
        self._version_actual = version_actual
        self._pasos = dict(pasos)

    @property
    def tipo_entidad(self) -> str:
        return self._tipo_entidad

    @property
    def version_actual(self) -> int:
        """La versión con la que el contexto escribe sus ítems."""
        return self._version_actual

    def actualizar(self, item: Mapping[str, Any]) -> dict[str, Any]:
        """Devuelve una copia del ítem en la versión actual. Nunca modifica el original."""
        tipo = item.get("tipoEntidad")
        if tipo != self._tipo_entidad:
            raise TipoDeEntidadInesperado(f"Se esperaba {self._tipo_entidad!r}, llegó {tipo!r}.")

        version = _leer_version(item.get("schemaVersion"), self._tipo_entidad)
        if version > self._version_actual:
            raise VersionDeEsquemaFutura(
                f"{self._tipo_entidad}: schemaVersion {version} es mayor que la actual "
                f"({self._version_actual}). Lo escribió un código más nuevo."
            )

        # Copia profunda: un paso puede modificar listas o mapas anidados en su sitio.
        resultado = copy.deepcopy(dict(item))
        for paso in range(version, self._version_actual):
            resultado = self._pasos[paso](resultado)
            # La cadena pone la versión: quien escribe un paso no puede olvidarse.
            resultado["schemaVersion"] = paso + 1
        # También cuando no hay pasos: un Decimal(3) de DynamoDB sale como int.
        resultado["schemaVersion"] = self._version_actual
        return resultado


def _leer_version(valor: object, tipo_entidad: str) -> int:
    """`schemaVersion` como int. Acepta Decimal entero porque así lo devuelve boto3."""
    if type(valor) is int:  # type() y no isinstance(): True no es una versión
        version = valor
    elif isinstance(valor, Decimal) and valor.is_finite() and valor == valor.to_integral_value():
        version = int(valor)
    else:
        raise VersionDeEsquemaInvalida(f"{tipo_entidad}: schemaVersion falta o no es un entero.")
    if version < 1:
        raise VersionDeEsquemaInvalida(f"{tipo_entidad}: schemaVersion debe ser 1 o mayor.")
    return version
