"""Naturaleza de un gasto: fijo o variable. Solo la llevan los gastos (copia de transacciones,
ADR 0012)."""

from enum import StrEnum


class NaturalezaGasto(StrEnum):
    FIJO = "FIJO"
    VARIABLE = "VARIABLE"
