"""División entera redondeada con los ,5 lejos del cero (ADR 0021, B5)."""

import pytest

from contextos.informes.dominio.redondeo import dividir_redondeando


@pytest.mark.parametrize(
    ("numerador", "divisor", "esperado"),
    [
        (31, 2, 16),  # 15,5 → 16
        (-31, 2, -16),  # −15,5 → −16
        (10, 3, 3),  # 3,33… → 3
        (-10, 3, -3),
        (20, 3, 7),  # 6,66… → 7
        (0, 7, 0),
        (12400, 1, 12400),
    ],
)
def test_redondea_al_mas_cercano_con_el_medio_lejos_del_cero(
    numerador: int, divisor: int, esperado: int
) -> None:
    assert dividir_redondeando(numerador, divisor) == esperado


@pytest.mark.parametrize("divisor", [0, -2])
def test_el_divisor_tiene_que_ser_positivo(divisor: int) -> None:
    with pytest.raises(ValueError):
        dividir_redondeando(10, divisor)
