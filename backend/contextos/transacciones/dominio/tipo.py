"""Tipo de transacción."""

from enum import StrEnum


class Tipo(StrEnum):
    GASTO = "GASTO"
    INGRESO = "INGRESO"
