"""Las categorías de gasto que puede sugerir la IA.

Copia a propósito de las de transacciones (ADR 0012): los contextos no se importan. Un test de
contrato comprueba que coinciden con `CategoriaGasto` de contratos/api/openapi.yaml y con el
esquema de la IA (contratos/ia/extraccion-ticket.v1.json).
"""

from enum import StrEnum


class CategoriaGasto(StrEnum):
    VIVIENDA = "VIVIENDA"
    SUMINISTROS = "SUMINISTROS"
    ALIMENTACION = "ALIMENTACION"
    RESTAURANTES = "RESTAURANTES"
    TRANSPORTE = "TRANSPORTE"
    SALUD = "SALUD"
    OCIO = "OCIO"
    ROPA = "ROPA"
    SUSCRIPCIONES = "SUSCRIPCIONES"
    EDUCACION = "EDUCACION"
    REGALOS = "REGALOS"
    OTROS_GASTOS = "OTROS_GASTOS"
