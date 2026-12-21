"""Las cuatro partes de un archivo de portabilidad, una por contexto dueño (plan 3.3 y 3.6)."""

from __future__ import annotations

from collections.abc import Iterable

PARTES: tuple[str, ...] = ("transacciones", "plantillas", "presupuestos", "recurrentes")


def partes_completas(esperadas: Iterable[str], presentes: Iterable[str]) -> bool:
    """True si están todas las esperadas. Las que sobran (desconocidas) no cuentan."""
    return set(esperadas) <= set(presentes)
