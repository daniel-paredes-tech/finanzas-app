"""Tests de la conversión a int de los números que devuelve DynamoDB (boto3 da Decimal)."""

from decimal import Decimal

import pytest

from compartido.enteros import NoEsUnEntero, a_entero


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        (7, 7),
        (0, 0),
        (-3, -3),
        (Decimal("7"), 7),
        (Decimal("7.0"), 7),
        (Decimal("-12"), -12),
        (Decimal("1E+2"), 100),
    ],
)
def test_convierte_enteros_y_decimal_enteros(valor: object, esperado: int) -> None:
    resultado = a_entero(valor, "version")

    assert resultado == esperado
    assert type(resultado) is int


@pytest.mark.parametrize(
    "valor",
    [
        Decimal("7.5"),
        Decimal("NaN"),
        Decimal("Infinity"),
        7.0,  # boto3 nunca da float: si llega uno, algo va mal
        "7",
        True,  # bool es subclase de int: True no es un 1
        None,
    ],
)
def test_rechaza_lo_que_no_es_un_entero(valor: object) -> None:
    with pytest.raises(NoEsUnEntero):
        a_entero(valor, "version")


def test_el_error_nombra_el_atributo_pero_no_el_valor() -> None:
    # El valor puede ser un importe: no debe acabar en los logs.
    with pytest.raises(NoEsUnEntero) as error:
        a_entero(Decimal("1234.56"), "importeCentimos")

    assert "importeCentimos" in str(error.value)
    assert "1234" not in str(error.value)
