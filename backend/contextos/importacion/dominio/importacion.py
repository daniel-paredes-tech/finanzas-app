"""Una importación y su informe (ADR 0020).

Estados: `ESPERANDO_ARCHIVO` → `PROCESANDO` → `COMPLETADA` o `RECHAZADA`. El informe se rellena
al terminar. Sin E/S.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from enum import StrEnum

from contextos.importacion.dominio.extracto import ErrorDeFila

LIMITE_DIARIO = 3
TAMANO_MAXIMO_BYTES = 1024 * 1024  # 1 MB


# Mantenimiento 01 (B2): una importación que sigue esperando el archivo o procesándolo más de
# esto se muestra RECHAZADA. Cubre lo más que puede tardar: la hora de reintentos del evento de
# S3 hacia el procesador, más el procesado (3 min) y margen.
PLAZO_DE_PROCESADO = timedelta(minutes=90)
MOTIVO_PLAZO_AGOTADO = (
    "No se terminó de procesar a tiempo. Si quieres importar el archivo, vuelve a subirlo: "
    "lo que ya estuviera importado no se duplica."
)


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

    def visible_en(self, ahora: datetime) -> Importacion:
        """La importación que se muestra (mantenimiento 01, B2): si se atascó, RECHAZADA por
        plazo. Es solo para mostrarla: no se guarda nunca (si el procesador termina después,
        gana el estado real)."""
        if not self.estado.terminada and ahora - self.creada_en > PLAZO_DE_PROCESADO:
            return replace(
                self, estado=Estado.RECHAZADA, informe=Informe(motivo_rechazo=MOTIVO_PLAZO_AGOTADO)
            )
        return self
