"""Naturaleza de un gasto: comprometido (fijo) o libre (variable). Solo la llevan los gastos."""

from enum import StrEnum


class NaturalezaGasto(StrEnum):
    FIJO = "FIJO"
    VARIABLE = "VARIABLE"
