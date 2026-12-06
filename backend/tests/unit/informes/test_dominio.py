"""Dominio de informes: movimiento, tasa de ahorro y resumen mensual (ADR 0017)."""

from datetime import date

import pytest

from compartido.mes import Mes
from contextos.informes.dominio.errores import MovimientoInvalido
from contextos.informes.dominio.movimiento import Naturaleza, TipoMovimiento
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.dominio.tasa_ahorro import tasa_ahorro_puntos_basicos
from tests.unit.informes.falsos import DICIEMBRE, movimiento

# --- Tasa de ahorro ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ingresos", "gastos", "esperada"),
    [
        (100000, 75000, 2500),  # 25 %
        (100000, 0, 10000),  # todo ahorrado
        (100000, 100000, 0),
        (100000, 150000, -5000),  # gasta más de lo que ingresa
        (3, 2, 3333),  # 33,333... → 3333
        (3, 1, 6667),  # 66,666... → 6667
        (20000, 19999, 1),  # 0,5 pb → 1 (el .5 se aleja del cero)
        (20000, 20001, -1),  # −0,5 pb → −1
        (40000, 39999, 0),  # 0,25 pb → 0
        (1, 100000000, -999999990000),  # 1 céntimo de ingresos y el gasto máximo
    ],
)
def test_tasa_de_ahorro(ingresos: int, gastos: int, esperada: int) -> None:
    assert tasa_ahorro_puntos_basicos(ingresos, gastos) == esperada


@pytest.mark.parametrize("ingresos", [0, -5])
def test_sin_ingresos_no_hay_tasa(ingresos: int) -> None:
    assert tasa_ahorro_puntos_basicos(ingresos, 1250) is None


def test_la_tasa_es_un_entero_y_no_un_float() -> None:
    assert type(tasa_ahorro_puntos_basicos(3, 2)) is int


# --- Movimiento ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "cambios",
    [
        pytest.param({"importe_centimos": 0}, id="importe-cero"),
        pytest.param({"importe_centimos": 100000001}, id="importe-de-mas"),
        pytest.param({"importe_centimos": True}, id="importe-bool"),
        pytest.param({"version": 0}, id="version-cero"),
        pytest.param({"categoria": "restaurantes"}, id="categoria-en-minusculas"),
        pytest.param({"metodo_pago": ""}, id="metodo-vacio"),
        pytest.param({"id": "a#b"}, id="id-con-almohadilla"),
        pytest.param({"naturaleza": None}, id="gasto-sin-naturaleza"),
        pytest.param(
            {"tipo": TipoMovimiento.INGRESO, "naturaleza": Naturaleza.FIJO},
            id="ingreso-con-naturaleza",
        ),
    ],
)
def test_movimiento_no_valido(cambios: dict[str, object]) -> None:
    with pytest.raises(MovimientoInvalido):
        movimiento(**cambios)  # type: ignore[arg-type]


def test_una_categoria_nueva_no_obliga_a_tocar_informes() -> None:
    """Informes no copia los catálogos (ADR 0017): cualquier código con la forma vale."""
    assert movimiento(categoria="MASCOTAS").categoria == "MASCOTAS"


# --- Resumen mensual -----------------------------------------------------------------------


def test_un_mes_sin_movimientos_es_todo_cero() -> None:
    resumen = ResumenMensual.calcular(DICIEMBRE, [])

    assert resumen == ResumenMensual(DICIEMBRE)
    assert resumen.tasa_ahorro_puntos_basicos is None
    assert resumen.num_transacciones == 0


def test_resumen_de_un_mes() -> None:
    movimientos = [
        movimiento(
            "n",
            tipo=TipoMovimiento.INGRESO,
            importe_centimos=200000,
            categoria="NOMINA",
            metodo_pago="TRANSFERENCIA",
        ),
        movimiento(
            "a",
            importe_centimos=80000,
            categoria="VIVIENDA",
            naturaleza=Naturaleza.FIJO,
            metodo_pago="TRANSFERENCIA",
        ),
        movimiento("b", importe_centimos=1250),
        movimiento("c", importe_centimos=750, categoria="RESTAURANTES", metodo_pago="BIZUM"),
        movimiento(
            "d", importe_centimos=3000, categoria="SUSCRIPCIONES", naturaleza=Naturaleza.FIJO
        ),
    ]

    resumen = ResumenMensual.calcular(DICIEMBRE, movimientos)

    assert (resumen.ingresos, resumen.gastos, resumen.fijos, resumen.variables) == (
        200000,
        85000,
        83000,
        2000,
    )
    assert dict(resumen.por_categoria) == {
        "NOMINA": 200000,
        "RESTAURANTES": 2000,
        "SUSCRIPCIONES": 3000,
        "VIVIENDA": 80000,
    }
    # Solo gastos: la nómina por transferencia no cuenta como "cómo pago".
    assert dict(resumen.por_metodo_pago) == {"BIZUM": 750, "TARJETA": 4250, "TRANSFERENCIA": 80000}
    assert resumen.num_transacciones == 5
    assert resumen.tasa_ahorro_puntos_basicos == 5750


def test_el_orden_de_los_movimientos_no_cambia_el_resultado() -> None:
    movimientos = [movimiento(str(n), importe_centimos=100 + n) for n in range(5)]

    assert ResumenMensual.calcular(DICIEMBRE, movimientos) == ResumenMensual.calcular(
        DICIEMBRE, list(reversed(movimientos))
    )


def test_un_movimiento_de_otro_mes_es_un_error() -> None:
    with pytest.raises(MovimientoInvalido):
        ResumenMensual.calcular(Mes(2026, 11), [movimiento(fecha=date(2026, 12, 1))])


def test_los_desgloses_no_se_pueden_modificar() -> None:
    resumen = ResumenMensual.calcular(DICIEMBRE, [movimiento()])

    with pytest.raises(TypeError):
        resumen.por_categoria["RESTAURANTES"] = 0  # type: ignore[index]
