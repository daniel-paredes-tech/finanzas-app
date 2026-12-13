"""Categorías de gasto: las que pueden ser "principales" en el resumen del mes.

Copia a propósito de la lista de transacciones (ADR 0012): los contextos no se importan. Un test
de contrato comprueba que coincide con `CategoriaGasto` de contratos/api/openapi.yaml.
"""

from __future__ import annotations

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

    @classmethod
    def desde_texto(cls, texto: object) -> CategoriaGasto | None:
        """La categoría con ese nombre exacto, o None si no es una categoría de gasto."""
        if not isinstance(texto, str):
            return None
        try:
            return cls(texto)
        except ValueError:
            return None
