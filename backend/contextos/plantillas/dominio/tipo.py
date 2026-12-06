"""Tipo de movimiento de una plantilla: gasto o ingreso (copia de transacciones, ADR 0012)."""

from enum import StrEnum


class Tipo(StrEnum):
    GASTO = "GASTO"
    INGRESO = "INGRESO"
