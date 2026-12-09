"""Método de pago (copia de transacciones, ADR 0012 y 0023; la comprueba un test de contrato)."""

from enum import StrEnum


class MetodoPago(StrEnum):
    EFECTIVO = "EFECTIVO"
    TARJETA = "TARJETA"
    BIZUM = "BIZUM"
    TRANSFERENCIA = "TRANSFERENCIA"
