"""Categorías y qué categorías admite cada tipo.

Copia a propósito de la de transacciones (ADR 0012): los contextos no se importan. Un test de
contrato comprueba que las dos coinciden con contratos/api/openapi.yaml.
"""

from enum import StrEnum

from contextos.recurrentes.dominio.tipo import Tipo


class Categoria(StrEnum):
    # Gastos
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
    # Ingresos
    NOMINA = "NOMINA"
    FREELANCE = "FREELANCE"
    VENTAS = "VENTAS"
    REGALOS_RECIBIDOS = "REGALOS_RECIBIDOS"
    OTROS_INGRESOS = "OTROS_INGRESOS"


_POR_TIPO: dict[Tipo, frozenset[Categoria]] = {
    Tipo.GASTO: frozenset(
        {
            Categoria.VIVIENDA,
            Categoria.SUMINISTROS,
            Categoria.ALIMENTACION,
            Categoria.RESTAURANTES,
            Categoria.TRANSPORTE,
            Categoria.SALUD,
            Categoria.OCIO,
            Categoria.ROPA,
            Categoria.SUSCRIPCIONES,
            Categoria.EDUCACION,
            Categoria.REGALOS,
            Categoria.OTROS_GASTOS,
        }
    ),
    Tipo.INGRESO: frozenset(
        {
            Categoria.NOMINA,
            Categoria.FREELANCE,
            Categoria.VENTAS,
            Categoria.REGALOS_RECIBIDOS,
            Categoria.OTROS_INGRESOS,
        }
    ),
}


def categorias_de(tipo: Tipo) -> frozenset[Categoria]:
    """Las categorías que admite un tipo de transacción."""
    return _POR_TIPO[tipo]
