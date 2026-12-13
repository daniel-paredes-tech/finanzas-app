"""De dónde viene una transacción (ADR 0005). La API crea MANUAL, PLANTILLA y TICKET;
RECURRENTE e IMPORTACION llegan por el evento TransaccionSolicitada."""

from enum import StrEnum


class Origen(StrEnum):
    MANUAL = "MANUAL"
    PLANTILLA = "PLANTILLA"
    RECURRENTE = "RECURRENTE"
    TICKET = "TICKET"
    IMPORTACION = "IMPORTACION"
