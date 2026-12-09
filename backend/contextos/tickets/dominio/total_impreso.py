"""El total de un ticket tal como sale impreso, en céntimos enteros (ADR 0025).

Reglas:
- Un separador (`,` o `.`) seguido de exactamente dos cifras al final es el decimal.
- Los demás separan miles, en grupos de tres, y no pueden ser el mismo que el decimal
  (`1,234,56` no es nada).
- Sin decimales, solo el punto separa miles, como en España: `1.234` son 1.234 €, pero
  `15,799` (¿15,79 con una cifra de más?) no se acepta.

Lo que no encaja (`15,7`, `1.23,45`) no se adivina: se descarta (`None`) y la persona escribe
el importe en la revisión. Sin float en ningún paso.
"""

import re

# El máximo de una transacción (1.000.000,00 €, ADR 0008): lo que no se podría registrar.
MAX_CENTIMOS = 100_000_000

_MONEDA = re.compile(r"€|\bEUR\b|\beuros?\b", re.IGNORECASE)
_DECIMAL = re.compile(r"(.*)([.,])([0-9]{2})")
_SIN_SEPARADOR = re.compile(r"[0-9]{1,7}")
_LARGO_MAXIMO = 30


def _miles(separador: str) -> re.Pattern[str]:
    """Grupos de tres cifras separados por `separador` (al menos uno)."""
    s = re.escape(separador)
    return re.compile(rf"[0-9]{{1,3}}(?:{s}[0-9]{{3}})+")


_MILES = {".": _miles("."), ",": _miles(",")}
# Separador de miles admitido según el decimal: el otro; sin decimales, solo el punto.
_MILES_SEGUN_DECIMAL = {",": ".", ".": ",", None: "."}


def interpretar_total(texto: str | None) -> int | None:
    if texto is None or len(texto) > _LARGO_MAXIMO:
        return None
    # Sin moneda y sin espacios ("1 234,56" es un separador de miles con espacio).
    limpio = "".join(_MONEDA.sub(" ", texto).split())
    separador_decimal: str | None = None
    entera, centimos = limpio, 0
    if decimal := _DECIMAL.fullmatch(limpio):
        entera, separador_decimal, centimos = decimal[1], decimal[2], int(decimal[3])
    miles = _MILES_SEGUN_DECIMAL[separador_decimal]
    if not (_SIN_SEPARADOR.fullmatch(entera) or _MILES[miles].fullmatch(entera)):
        return None
    total = int(entera.replace(miles, "")) * 100 + centimos
    return total if 0 < total <= MAX_CENTIMOS else None
