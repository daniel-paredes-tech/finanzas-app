"""De dónde viene una transacción. La API solo crea transacciones MANUAL; el resto llegarán
desde otros contextos (ADR 0005)."""

from enum import StrEnum


class Origen(StrEnum):
    MANUAL = "MANUAL"
    PLANTILLA = "PLANTILLA"
    RECURRENTE = "RECURRENTE"
    TICKET = "TICKET"
    IMPORTACION = "IMPORTACION"
