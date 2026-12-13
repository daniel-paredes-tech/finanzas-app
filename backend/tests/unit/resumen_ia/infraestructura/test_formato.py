"""Formato español de importes, porcentajes y meses (para el email y para la IA)."""

import pytest

from compartido.mes import Mes
from contextos.resumen_ia.infraestructura.formato import (
    con_signo,
    euros,
    mes_en_texto,
    porcentaje,
)


@pytest.mark.parametrize(
    ("centimos", "texto"),
    [
        (0, "0,00 €"),
        (5, "0,05 €"),
        (123456, "1.234,56 €"),
        (100000000, "1.000.000,00 €"),
        (-149000, "-1.490,00 €"),
    ],
)
def test_euros(centimos: int, texto: str) -> None:
    assert euros(centimos) == texto


@pytest.mark.parametrize(
    ("puntos_basicos", "texto"),
    [(2500, "25,00 %"), (5333, "53,33 %"), (-1667, "-16,67 %"), (7, "0,07 %"), (-5, "-0,05 %")],
)
def test_porcentaje(puntos_basicos: int, texto: str) -> None:
    assert porcentaje(puntos_basicos) == texto


def test_con_signo() -> None:
    assert con_signo(euros, 30000) == "+300,00 €"
    assert con_signo(euros, -30000) == "-300,00 €"
    assert con_signo(porcentaje, 0) == "0,00 %"


def test_mes_en_texto() -> None:
    assert mes_en_texto(Mes(2026, 11)) == "noviembre de 2026"
    assert mes_en_texto(Mes(2027, 1)) == "enero de 2027"
