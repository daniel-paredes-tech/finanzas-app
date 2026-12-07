"""Tests de qué presupuestos se avisan con un resumen del mes (ADR 0022)."""

from datetime import UTC, datetime

from compartido.mes import Mes
from contextos.presupuestos.dominio.aviso import AvisoDePresupuesto, avisos_por_superar
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.presupuesto import Presupuesto

INICIO = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
DICIEMBRE = Mes(2026, 12)
OCIO = Presupuesto.crear(CategoriaGasto.OCIO, 20000, INICIO)
ROPA = Presupuesto.crear(CategoriaGasto.ROPA, 5000, INICIO)


def test_avisa_solo_de_los_superados() -> None:
    gastos = {"OCIO": 20001, "ROPA": 5000, "NOMINA": 999999}

    avisos = avisos_por_superar([OCIO, ROPA], gastos, DICIEMBRE, DICIEMBRE)

    assert avisos == [AvisoDePresupuesto(CategoriaGasto.OCIO, DICIEMBRE, 20000, 20001)]


def test_una_categoria_sin_gasto_no_se_supera() -> None:
    assert avisos_por_superar([OCIO], {}, DICIEMBRE, DICIEMBRE) == []


def test_un_mes_pasado_no_se_avisa() -> None:
    """D6: editar un gasto de noviembre en diciembre no manda un aviso de noviembre."""
    noviembre = Mes(2026, 11)

    assert avisos_por_superar([OCIO], {"OCIO": 99999}, noviembre, DICIEMBRE) == []


def test_un_mes_futuro_si_se_avisa() -> None:
    enero = Mes(2027, 1)

    avisos = avisos_por_superar([OCIO], {"OCIO": 99999}, enero, DICIEMBRE)

    assert [a.mes for a in avisos] == [enero]


def test_varios_superados_en_orden_de_categoria() -> None:
    avisos = avisos_por_superar([ROPA, OCIO], {"OCIO": 30000, "ROPA": 6000}, DICIEMBRE, DICIEMBRE)

    assert [a.categoria for a in avisos] == [CategoriaGasto.OCIO, CategoriaGasto.ROPA]
