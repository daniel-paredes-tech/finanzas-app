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
# Como mucho 13 dígitos enteros: con los 2 decimales son 15, por debajo de _MAX_CENTIMOS.
# Se comprueba antes de convertir, así un texto enorme nunca llega a Decimal ni a int.
_IMPORTE = re.compile(r"-?[0-9]{1,13}(?:[.,][0-9]{1,2})?")
_MONEDA = re.compile(r"[A-Z]{3}")

# 2**53 - 1 (Number.MAX_SAFE_INTEGER): el mayor entero que un number de JavaScript guarda
# sin perder precisión. Los céntimos llegan al frontend en JSON, así que no deben pasar de
# aquí. También queda muy por debajo de los 38 dígitos que admite un número de DynamoDB.
_MAX_CENTIMOS = 2**53 - 1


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
        if abs(self.centimos) > _MAX_CENTIMOS:
            raise DineroInvalido("El importe está fuera del rango admitido.")
        if not isinstance(self.moneda, str) or not _MONEDA.fullmatch(self.moneda):
            raise DineroInvalido("La moneda debe ser un código ISO 4217 en mayúsculas (EUR).")

    @classmethod
    def cero(cls, moneda: str = "EUR") -> Dinero:
        return cls(0, moneda)

    @classmethod
    def desde_texto(cls, texto: object, moneda: str = "EUR") -> Dinero:
        """Convierte "12,34" o "12.34" en 1234 céntimos.

        Rechaza lo ambiguo ("12,345", "1.234,56"): mejor un error que un importe por mil.
        """
        # Un JSON con "importe": null llega como None: es un importe inválido, no un fallo.
        if not isinstance(texto, str):
            raise DineroInvalido("El importe debe ser un texto como 12,34.")
        limpio = texto.strip()
        if not _IMPORTE.fullmatch(limpio):
            raise DineroInvalido(
                "Formato de importe no válido: usa 12,34 o 12.34, sin separador de miles "
                "y con 13 cifras enteras como máximo."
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
