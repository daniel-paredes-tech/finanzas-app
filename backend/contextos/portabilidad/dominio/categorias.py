"""Las categorías por su nombre en español, para `transacciones.csv` (plan 8).

Portabilidad no puede usar los catálogos de otros contextos (no se importan entre sí): esta
copia la vigila un test de contrato contra la de importacion (precedente: ADR 0023).
"""

from __future__ import annotations

from types import MappingProxyType

CATEGORIAS_GASTO = MappingProxyType(
    {
        "ALIMENTACION": "Alimentación",
        "RESTAURANTES": "Restaurantes",
        "TRANSPORTE": "Transporte",
        "OCIO": "Ocio",
        "VIVIENDA": "Vivienda",
        "SUMINISTROS": "Suministros",
        "SALUD": "Salud",
        "ROPA": "Ropa",
        "SUSCRIPCIONES": "Suscripciones",
        "EDUCACION": "Educación",
        "REGALOS": "Regalos",
        "OTROS_GASTOS": "Otros gastos",
    }
)
CATEGORIAS_INGRESO = MappingProxyType(
    {
        "NOMINA": "Nómina",
        "FREELANCE": "Freelance",
        "VENTAS": "Ventas",
        "REGALOS_RECIBIDOS": "Regalos recibidos",
        "OTROS_INGRESOS": "Otros ingresos",
    }
)
METODOS_DE_PAGO = frozenset({"EFECTIVO", "TARJETA", "BIZUM", "TRANSFERENCIA"})
NATURALEZAS = frozenset({"FIJO", "VARIABLE"})
ORIGENES = frozenset({"MANUAL", "PLANTILLA", "RECURRENTE", "TICKET", "IMPORTACION"})
