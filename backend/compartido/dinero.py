"""Dinero: un importe en céntimos enteros con su moneda. Objeto de valor inmutable.

Nunca usa float: 0.1 + 0.2 no es 0.3 en binario. El texto se convierte con Decimal.
Los mensajes de error no incluyen el importe: pueden acabar en los logs y son datos
financieros de una persona (docs/producto.md, "Privacidad").
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal
from functools import total_ordering

# [0-9] y no \d: \d también acepta dígitos de otros alfabetos ("١٢").
_IMPORTE = re.compile(r"-?[0-9]+(?:[.,][0-9]{1,2})?")
_MONEDA = re.compile(r"[A-Z]{3}")


class DineroInvalido(ValueError):
    """Importe que no es un entero de céntimos, texto que no es un importe o moneda no válida."""


class MonedasDistintas(ValueError):
    """Se ha intentado operar o comparar importes de monedas distintas."""


@total_ordering
@dataclass(frozen=True, slots=True)
class Dinero:
    """Importe en céntimos. Admite cero y negativos (un ahorro puede ser negativo)."""

    centimos: int
    moneda: str = "EUR"

    def __post_init__(self) -> None:
        # type() y no isinstance(): bool es subclase de int y Dinero(True) no debe valer 1.
        if type(self.centimos) is not int:
            raise DineroInvalido(
                f"El importe debe ser un entero de céntimos, no {type(self.centimos).__name__}."
            )
        if not isinstance(self.moneda, str) or not _MONEDA.fullmatch(self.moneda):
            raise DineroInvalido("La moneda debe ser un código ISO 4217 en mayúsculas (EUR).")

    @classmethod
    def cero(cls, moneda: str = "EUR") -> Dinero:
        return cls(0, moneda)

    @classmethod
    def desde_texto(cls, texto: str, moneda: str = "EUR") -> Dinero:
        """Convierte "12,34" o "12.34" en 1234 céntimos.

        Rechaza lo ambiguo ("12,345", "1.234,56"): mejor un error que un importe por mil.
        """
        limpio = texto.strip()
        if not _IMPORTE.fullmatch(limpio):
            raise DineroInvalido(
                "Formato de importe no válido: usa 12,34 o 12.34, sin separador de miles."
            )
        # Decimal("0.1") * 100 == 10 exacto. Con float, algunos importes perderían un céntimo.
        return cls(int(Decimal(limpio.replace(",", ".")) * 100), moneda)

    def __add__(self, otro: Dinero) -> Dinero:
        if not isinstance(otro, Dinero):
            return NotImplemented
        self._exigir_misma_moneda(otro)
        return Dinero(self.centimos + otro.centimos, self.moneda)

    def __sub__(self, otro: Dinero) -> Dinero:
        if not isinstance(otro, Dinero):
            return NotImplemented
        self._exigir_misma_moneda(otro)
        return Dinero(self.centimos - otro.centimos, self.moneda)

    def __lt__(self, otro: Dinero) -> bool:
        # total_ordering deriva <=, > y >= de este método y de __eq__.
        if not isinstance(otro, Dinero):
            return NotImplemented
        self._exigir_misma_moneda(otro)
        return self.centimos < otro.centimos

    def _exigir_misma_moneda(self, otro: Dinero) -> None:
        if self.moneda != otro.moneda:
            raise MonedasDistintas(f"No se puede operar {self.moneda} con {otro.moneda}.")
