"""De dónde viene una transacción (ADR 0005). La API crea MANUAL y PLANTILLA (y TICKET en
la etapa 8); RECURRENTE e IMPORTACION llegarán por el evento TransaccionSolicitada."""

from enum import StrEnum


class Origen(StrEnum):
    MANUAL = "MANUAL"
    PLANTILLA = "PLANTILLA"
    RECURRENTE = "RECURRENTE"
    TICKET = "TICKET"
    IMPORTACION = "IMPORTACION"
