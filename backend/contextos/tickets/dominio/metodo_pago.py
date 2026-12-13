"""Los métodos de pago que se pueden leer en un ticket: un subconjunto de los de transacciones
(`MetodoPagoDeTicket` en contratos/api/openapi.yaml). Un Bizum o una transferencia no dejan
ticket."""

from enum import StrEnum


class MetodoPagoDeTicket(StrEnum):
    EFECTIVO = "EFECTIVO"
    TARJETA = "TARJETA"
