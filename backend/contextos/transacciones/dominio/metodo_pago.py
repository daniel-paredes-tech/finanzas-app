"""Método de pago (docs/producto.md, decisión 2 de la etapa 2)."""

from enum import StrEnum


class MetodoPago(StrEnum):
    EFECTIVO = "EFECTIVO"
    TARJETA = "TARJETA"
    BIZUM = "BIZUM"
    TRANSFERENCIA = "TRANSFERENCIA"
