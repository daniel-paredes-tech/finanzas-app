"""Tasa de ahorro en puntos básicos enteros (ADR 0017): 10000 = 100 %.

`(ingresos − gastos) / ingresos`, redondeada al entero más cercano con los .5 lejos del cero.
Sin ingresos, `None`: nunca se divide entre cero. Solo aritmética entera: ni floats ni Decimal.
"""

PUNTOS_BASICOS = 10_000


def tasa_ahorro_puntos_basicos(ingresos: int, gastos: int) -> int | None:
    if ingresos <= 0:
        return None
    numerador = (ingresos - gastos) * PUNTOS_BASICOS
    cociente, resto = divmod(abs(numerador), ingresos)
    if 2 * resto >= ingresos:
        cociente += 1
    return cociente if numerador >= 0 else -cociente
