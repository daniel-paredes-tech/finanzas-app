"""Cupo diario por persona (ADR 0019): cuántas peticiones puede hacer cada usuario al día.

Pieza técnica transversal, sin AWS: decide la ventana (un día UTC), el límite según el tipo de
petición y cuánto falta para el cambio de día. El contador lo implementa un adaptador detrás del
puerto `ContadorDeCupo` (DynamoDB en `plataforma/cupo/infraestructura/`).

Es un **límite de uso**, no una proyección: se incrementa, como el cupo de fotos
(`docs/modelo-datos.md`). Que un reintento gaste una unidad más es aceptable.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from typing import Protocol

_DIAS_HASTA_QUE_CADUCA = 2
_METODOS_DE_LECTURA = frozenset({"GET", "HEAD"})


class TipoDePeticion(StrEnum):
    """El valor es el nombre del atributo del contador en el ítem del cupo."""

    ESCRITURA = "escrituras"
    LECTURA = "lecturas"


def tipo_de_metodo(metodo: str) -> TipoDePeticion:
    """GET y HEAD son lecturas; lo demás (también lo desconocido) gasta el cupo de escrituras."""
    if metodo.upper() in _METODOS_DE_LECTURA:
        return TipoDePeticion.LECTURA
    return TipoDePeticion.ESCRITURA


def _entero_positivo(valor: object, nombre: str) -> int:
    if isinstance(valor, bool) or not isinstance(valor, int) or valor < 1:
        raise ValueError(f"El límite de {nombre} debe ser un entero positivo.")
    return valor


@dataclass(frozen=True, slots=True)
class LimitesDeCupo:
    escrituras: int = 300
    lecturas: int = 3000

    def __post_init__(self) -> None:
        _entero_positivo(self.escrituras, "escrituras")
        _entero_positivo(self.lecturas, "lecturas")

    def de(self, tipo: TipoDePeticion) -> int:
        return self.escrituras if tipo is TipoDePeticion.ESCRITURA else self.lecturas


@dataclass(frozen=True, slots=True)
class VentanaDeCupo:
    """Un usuario y un día UTC: lo que comparte un mismo contador."""

    usuario: str
    dia: date

    @classmethod
    def de_instante(cls, usuario: str, instante: datetime) -> VentanaDeCupo:
        if not isinstance(usuario, str) or not usuario or "#" in usuario:
            raise ValueError("El usuario del cupo debe ser un texto no vacío y sin '#'.")
        if instante.tzinfo is None or instante.utcoffset() is None:
            raise ValueError("La hora del cupo debe llevar zona horaria.")
        return cls(usuario, instante.astimezone(UTC).date())

    @property
    def clave(self) -> str:
        return f"cupo#{self.usuario}#{self.dia.isoformat()}"

    @property
    def _inicio(self) -> datetime:
        return datetime.combine(self.dia, time.min, tzinfo=UTC)

    @property
    def expira_en(self) -> int:
        """Segundos desde 1970 (TTL de DynamoDB): dos días después del inicio de la ventana."""
        return int((self._inicio + timedelta(days=_DIAS_HASTA_QUE_CADUCA)).timestamp())

    def segundos_hasta_el_cambio(self, instante: datetime) -> int:
        """Para `Retry-After`. `instante` es de esta ventana, así que el fin del día queda
        estrictamente después: redondeando hacia arriba, el resultado es al menos 1 (con 0, el
        cliente reintentaría antes de que cambie el día)."""
        fin = self._inicio + timedelta(days=1)
        return math.ceil((fin - instante).total_seconds())


class ContadorDeCupo(Protocol):
    def consumir(self, clave: str, tipo: TipoDePeticion, limite: int, expira_en: int) -> bool:
        """Suma 1 al contador `tipo` de `clave` si aún no ha llegado a `limite`.

        Devuelve False (sin sumar) si ya estaba en el límite.
        """
        ...


class CupoAgotado(Exception):
    """La persona ha gastado su cupo de hoy para este tipo de petición. Sin datos personales."""

    def __init__(self, tipo: TipoDePeticion, reintentar_en_segundos: int) -> None:
        super().__init__(f"Cupo diario de {tipo.value} agotado.")
        self.tipo = tipo
        self.reintentar_en_segundos = reintentar_en_segundos


def comprobar_cupo(
    contador: ContadorDeCupo,
    limites: LimitesDeCupo,
    usuario: str,
    metodo: str,
    ahora: datetime,
) -> None:
    """Consume una unidad del cupo de hoy o lanza `CupoAgotado`."""
    tipo = tipo_de_metodo(metodo)
    ventana = VentanaDeCupo.de_instante(usuario, ahora)
    if not contador.consumir(ventana.clave, tipo, limites.de(tipo), ventana.expira_en):
        raise CupoAgotado(tipo, ventana.segundos_hasta_el_cambio(ahora))
