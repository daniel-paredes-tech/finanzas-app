"""De la salida de la herramienta de la IA a una `LecturaDeTicket`, validada contra el esquema
del contrato (ADR 0025).

El modelo puede no respetar el esquema que se le da: aquí se vuelve a comprobar. No se usa la
librería `jsonschema` porque las Lambdas no empaquetan dependencias (ADR 0010); este validador
entiende solo lo que usa el esquema (objeto, `required`, `additionalProperties: false`,
`boolean`, `string` y `enum`) y falla con cualquier otra palabra clave, para que nadie amplíe el
esquema creyendo que se valida. Un test de contrato lo compara con `jsonschema`.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from contextos.tickets.aplicacion.extractor import LecturaImposible
from contextos.tickets.dominio.lectura import LecturaDeTicket
from contextos.tickets.infraestructura.esquema_de_extraccion import ESQUEMA

_RAIZ_ENTENDIDA = {
    "$schema",
    "$id",
    "title",
    "description",
    "type",
    "additionalProperties",
    "required",
    "properties",
}
_PROPIEDAD_ENTENDIDA = {"type", "description", "enum"}
_TIPOS = {"boolean": bool, "string": str}
# Del nombre del contrato al del dominio.
_CAMPOS = {
    "legible": "legible",
    "fechaImpresa": "fecha_impresa",
    "totalImpreso": "total_impreso",
    "comercio": "comercio",
    "categoria": "categoria",
    "metodoPago": "metodo_pago",
}


def errores_de_lectura(entrada: object, esquema: Mapping[str, Any] = ESQUEMA) -> list[str]:
    """Qué incumple `entrada`. Los mensajes nombran el campo, nunca su valor."""
    _exigir_esquema_entendido(esquema)
    if not isinstance(entrada, dict):
        return ["La salida no es un objeto."]
    propiedades: Mapping[str, Mapping[str, Any]] = esquema["properties"]
    errores = [f"Falta '{c}'." for c in esquema.get("required", []) if c not in entrada]
    for campo, valor in entrada.items():
        regla = propiedades.get(campo)
        if regla is None:
            errores.append("Hay un campo que no está en el esquema.")
        elif type(valor) is not _TIPOS[regla["type"]]:
            errores.append(f"'{campo}' no es del tipo esperado.")
        elif "enum" in regla and valor not in regla["enum"]:
            errores.append(f"'{campo}' no es un valor de la lista.")
    return errores


def lectura_desde_ia(entrada: object) -> LecturaDeTicket:
    """La lectura, o `LecturaImposible` si la salida no cumple el esquema."""
    errores = errores_de_lectura(entrada)
    if errores or not isinstance(entrada, dict):
        raise LecturaImposible(f"La salida de la IA no cumple el esquema ({len(errores)} errores).")
    return LecturaDeTicket(**{_CAMPOS[c]: v for c, v in entrada.items()})


def _exigir_esquema_entendido(esquema: Mapping[str, Any]) -> None:
    if set(esquema) - _RAIZ_ENTENDIDA or esquema.get("additionalProperties") is not False:
        raise ValueError("El esquema usa algo que este validador no entiende.")
    for campo, regla in esquema["properties"].items():
        if (
            set(regla) - _PROPIEDAD_ENTENDIDA
            or regla.get("type") not in _TIPOS
            or campo not in _CAMPOS
        ):
            raise ValueError(f"La propiedad '{campo}' usa algo que este validador no entiende.")
