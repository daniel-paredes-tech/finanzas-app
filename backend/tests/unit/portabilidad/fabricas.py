"""Datos comunes y carga perezosa de los tests de portabilidad (mejora 05, ADR 0036).

`modulo(...)` importa el código de producción **dentro de cada test**, no al cargar el archivo:
mientras el módulo no existe, cada test falla con su `ModuleNotFoundError` (el comportamiento aún
no existe) y no se rompe la recogida de todo `pytest`. Cuando el implementador crea el módulo, el
test pasa a comprobar de verdad. Devuelve `Any`: los tipos los fija el código real, no el test.

Interfaz que fijan estos tests (nombres de módulos, clases y métodos): ver la cabecera de cada
`test_*.py`. Los puertos falsos de `falsos.py` son la definición de los puertos.
"""

from __future__ import annotations

import importlib
from datetime import UTC, datetime
from typing import Any

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
OTRO_ID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
AHORA = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
PARTES = ("transacciones", "plantillas", "presupuestos", "recurrentes")

DOMINIO = "contextos.portabilidad.dominio"
APLICACION = "contextos.portabilidad.aplicacion"


def modulo(nombre: str) -> Any:
    return importlib.import_module(nombre)


def dominio(nombre: str) -> Any:
    return modulo(f"{DOMINIO}.{nombre}")


def aplicacion(nombre: str) -> Any:
    return modulo(f"{APLICACION}.{nombre}")
