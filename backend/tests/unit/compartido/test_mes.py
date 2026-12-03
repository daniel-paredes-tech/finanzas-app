"""Tests de Mes: un mes del calendario ("2026-12"), sin día ni zona horaria."""

from datetime import date

import pytest

from compartido.mes import Mes, MesInvalido


def test_desde_texto_y_vuelta_a_texto() -> None:
    mes = Mes.desde_texto("2026-02")

    assert (mes.anio, mes.numero) == (2026, 2)
    assert str(mes) == "2026-02"


@pytest.mark.parametrize(
    "texto", ["2026-13", "2026-00", "2026-1", "26-12", "2026/12", "2026-12-01", "", " 2026-12"]
)
def test_desde_texto_rechaza_lo_que_no_es_un_mes(texto: str) -> None:
    with pytest.raises(MesInvalido):
        Mes.desde_texto(texto)


@pytest.mark.parametrize("valor", [None, 202612, b"2026-12"])
def test_desde_texto_rechaza_lo_que_no_es_texto(valor: object) -> None:
    with pytest.raises(MesInvalido):
        Mes.desde_texto(valor)


def test_rechaza_numeros_fuera_de_rango_al_construir() -> None:
    with pytest.raises(MesInvalido):
        Mes(2026, 13)
    with pytest.raises(MesInvalido):
        Mes(0, 1)


def test_de_una_fecha() -> None:
    assert Mes.de_fecha(date(2026, 12, 31)) == Mes(2026, 12)


def test_contiene_una_fecha() -> None:
    diciembre = Mes(2026, 12)

    assert diciembre.contiene(date(2026, 12, 1))
    assert diciembre.contiene(date(2026, 12, 31))
    assert not diciembre.contiene(date(2027, 1, 1))
    assert not diciembre.contiene(date(2025, 12, 15))


def test_se_ordena_cronologicamente() -> None:
    assert Mes(2026, 2) < Mes(2026, 11) < Mes(2027, 1)
