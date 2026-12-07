"""División entera redondeada al más cercano, con los .5 lejos del cero (ADR 0017 y 0021).

Solo aritmética entera: ni floats ni Decimal. La usan la proyección y la comparativa; la tasa de
ahorro aplica la misma regla en `tasa_ahorro.py`.
"""


def dividir_redondeando(numerador: int, divisor: int) -> int:
    """`numerador ÷ divisor` redondeado al entero más cercano; ,5 → lejos del cero."""
    if divisor <= 0:
        raise ValueError("El divisor debe ser positivo.")
    cociente, resto = divmod(abs(numerador), divisor)
    if 2 * resto >= divisor:
        cociente += 1
    return cociente if numerador >= 0 else -cociente
