"""Las categorías por su nombre en español, como en la web (ADR 0020, E1).

Importacion no puede usar los catálogos de transacciones (los contextos no se importan entre
sí): esta copia la vigilan dos tests de contrato, uno contra el enum de la API y otro contra los
nombres de `frontend/src/dominio/catalogos.ts`.
"""

from __future__ import annotations

from types import MappingProxyType

from contextos.importacion.dominio.texto import clave

GASTO_POR_DEFECTO = "OTROS_GASTOS"
INGRESO_POR_DEFECTO = "OTROS_INGRESOS"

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

_POR_NOMBRE_GASTO = {clave(nombre): codigo for codigo, nombre in CATEGORIAS_GASTO.items()}
_POR_NOMBRE_INGRESO = {clave(nombre): codigo for codigo, nombre in CATEGORIAS_INGRESO.items()}


def categoria_por_nombre(nombre: str, es_gasto: bool) -> str | None:
    """El código de la categoría con ese nombre y de ese tipo, o None si no hay ninguna."""
    return (_POR_NOMBRE_GASTO if es_gasto else _POR_NOMBRE_INGRESO).get(clave(nombre))
