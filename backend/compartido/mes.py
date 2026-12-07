"""Mes: un mes del calendario ("2026-12"), sin día ni zona horaria. Objeto de valor inmutable.

Es una pieza de calendario, no de negocio: la usan las transacciones (listado del mes) y los
informes (`SUMMARY#<YYYY-MM>`, evolución).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

_MES = re.compile(r"([0-9]{4})-(0[1-9]|1[0-2])")


class MesInvalido(ValueError):
    """Texto que no es un mes con el formato YYYY-MM, o año o mes fuera de rango."""


@dataclass(frozen=True, slots=True, order=True)
class Mes:
    """`order=True` compara (anio, numero) en ese orden: el orden cronológico."""

    anio: int
    numero: int

    def __post_init__(self) -> None:
        if not 1 <= self.anio <= 9999 or not 1 <= self.numero <= 12:
            raise MesInvalido("El mes debe tener un año entre 1 y 9999 y un mes entre 1 y 12.")

    @classmethod
    def desde_texto(cls, texto: object) -> Mes:
        if not isinstance(texto, str) or (coincidencia := _MES.fullmatch(texto)) is None:
            raise MesInvalido("El mes debe tener el formato YYYY-MM (p. ej. 2026-12).")
        return cls(int(coincidencia[1]), int(coincidencia[2]))

    @classmethod
    def de_fecha(cls, fecha: date) -> Mes:
        return cls(fecha.year, fecha.month)

    def contiene(self, fecha: date) -> bool:
        return (fecha.year, fecha.month) == (self.anio, self.numero)

    def desplazar(self, meses: int) -> Mes:
        """El mes `meses` después (o antes, si es negativo): 2026-12 + 1 = 2027-01."""
        indice = self.anio * 12 + (self.numero - 1) + meses
        return Mes(indice // 12, indice % 12 + 1)

    def __str__(self) -> str:
        return f"{self.anio:04d}-{self.numero:02d}"
