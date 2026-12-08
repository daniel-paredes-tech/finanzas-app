"""Tipo de movimiento de un recurrente: gasto o ingreso (copia, ADR 0012 y 0023)."""

from enum import StrEnum


class Tipo(StrEnum):
    GASTO = "GASTO"
    INGRESO = "INGRESO"
