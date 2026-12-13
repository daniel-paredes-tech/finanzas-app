"""CifrasDelMes: la copia de los agregados de un mes que guarda resumen-ia (ADR 0026, D1)."""

import pytest

from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto
from contextos.resumen_ia.dominio.errores import CifrasNoValidas
from tests.unit.resumen_ia.dobles import cifras


def test_un_mes_con_movimientos() -> None:
    assert cifras(num_transacciones=1).tiene_movimientos is True


def test_un_mes_sin_movimientos() -> None:
    vacio = cifras(
        ingresos=0, gastos=0, fijos=0, variables=0, por_categoria={}, tasa=None, num_transacciones=0
    )

    assert vacio.tiene_movimientos is False


@pytest.mark.parametrize("campo", ["ingresos", "gastos", "fijos", "variables", "num_transacciones"])
def test_rechaza_negativos(campo: str) -> None:
    with pytest.raises(CifrasNoValidas):
        cifras(**{campo: -1})  # type: ignore[arg-type]


@pytest.mark.parametrize("campo", ["ingresos", "gastos", "num_transacciones"])
def test_rechaza_lo_que_no_es_un_entero(campo: str) -> None:
    with pytest.raises(CifrasNoValidas):
        cifras(**{campo: True})  # type: ignore[arg-type]
    with pytest.raises(CifrasNoValidas):
        cifras(**{campo: 1.5})  # type: ignore[arg-type]


@pytest.mark.parametrize("importe", [0, -5])
def test_rechaza_una_categoria_sin_importe(importe: int) -> None:
    with pytest.raises(CifrasNoValidas):
        cifras(por_categoria={CategoriaGasto.OCIO: importe})


def test_la_tasa_puede_ser_negativa_o_nula() -> None:
    assert cifras(tasa=-1500).tasa_ahorro_puntos_basicos == -1500
    assert cifras(tasa=None).tasa_ahorro_puntos_basicos is None
