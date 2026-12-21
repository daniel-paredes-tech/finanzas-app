"""Cuántos elementos de cada tipo lleva un archivo (exportado o importado)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Recuento:
    transacciones: int
    plantillas: int
    presupuestos: int
    recurrentes: int
