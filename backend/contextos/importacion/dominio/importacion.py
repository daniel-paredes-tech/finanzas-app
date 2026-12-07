"""Una importación y su informe (ADR 0020).

Estados: `ESPERANDO_ARCHIVO` → `PROCESANDO` → `COMPLETADA` o `RECHAZADA`. El informe se rellena
al terminar. Sin E/S.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum

from contextos.importacion.dominio.extracto import ErrorDeFila

LIMITE_DIARIO = 3
TAMANO_MAXIMO_BYTES = 1024 * 1024  # 1 MB


class Estado(StrEnum):
    ESPERANDO_ARCHIVO = "ESPERANDO_ARCHIVO"
    PROCESANDO = "PROCESANDO"
    COMPLETADA = "COMPLETADA"
    RECHAZADA = "RECHAZADA"

    @property
    def terminada(self) -> bool:
        return self in (Estado.COMPLETADA, Estado.RECHAZADA)


@dataclass(frozen=True, slots=True)
class PosibleDuplicada:
    """Una fila nueva con la misma fecha e importe que un movimiento no importado."""

    fila: int
    fecha: date
    importe_centimos: int  # sin signo, como en la API
    concepto: str
    parecida_a: str  # el id del movimiento parecido


@dataclass(frozen=True, slots=True)
class Informe:
    filas_totales: int = 0
    nuevas: int = 0
    ya_importadas: int = 0
    posibles_duplicadas: tuple[PosibleDuplicada, ...] = ()
    errores: tuple[ErrorDeFila, ...] = ()
    motivo_rechazo: str | None = None


@dataclass(frozen=True, slots=True)
class Importacion:
    id: str
    estado: Estado
    creada_en: datetime
    informe: Informe = field(default_factory=Informe)

    @classmethod
    def nueva(cls, id_: str, ahora: datetime) -> Importacion:
        return cls(id_, Estado.ESPERANDO_ARCHIVO, ahora)
