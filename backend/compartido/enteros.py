"""Conversión a int de los números que devuelve DynamoDB.

boto3 devuelve todos los números como Decimal (`{"N": "3"}` → `Decimal("3")`). Los atributos
que el modelo define como enteros (`version`, `schemaVersion`, `importeCentimos`...) se
convierten aquí, comprobando que lo sean: un `Decimal("7.5")` en `version` es un ítem roto
y debe fallar, no truncarse a 7 en silencio.

No importa nada de AWS: trabaja con valores ya deserializados.
"""

from decimal import Decimal


class NoEsUnEntero(ValueError):
    """El valor no es un entero (o un Decimal entero y finito)."""


def a_entero(valor: object, atributo: str) -> int:
    """Devuelve `valor` como int. `atributo` solo sirve para el mensaje de error.

    El mensaje nombra el atributo pero no incluye el valor: puede ser un importe.
    """
    # type() y no isinstance(): bool es subclase de int y True no es un 1.
    if type(valor) is int:
        return valor
    if isinstance(valor, Decimal) and valor.is_finite() and valor == valor.to_integral_value():
        return int(valor)
    raise NoEsUnEntero(f"El atributo {atributo!r} falta o no es un entero.")
