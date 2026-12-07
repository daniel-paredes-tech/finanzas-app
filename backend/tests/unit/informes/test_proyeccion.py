"""Proyección a fin de mes y "cuánto puedo gastar hoy" (ADR 0021): funciones puras, sin mocks.

Cuentas de referencia (diciembre de 2026 tiene 31 días):
- proyección = fijos + recurrentes + redondear(variablesHastaHoy × 31 ÷ díaDeHoy) + futuros;
- puedo gastar = suelo((ingresos − fijos − recurrentes − hastaHoy − futuros) ÷ díasRestantes).
"""

from datetime import date

import pytest

from compartido.mes import Mes
from contextos.informes.dominio.errores import MovimientoInvalido
from contextos.informes.dominio.movimiento import Movimiento, Naturaleza, TipoMovimiento
from contextos.informes.dominio.proyeccion import (
    MotivoSinPuedoGastar,
    ProyeccionInvalida,
    calcular_proyeccion,
)
from tests.unit.informes.falsos import movimiento


def gasto(id_: str, fecha: date, importe: int, naturaleza: Naturaleza) -> Movimiento:
    return movimiento(id_, fecha=fecha, importe_centimos=importe, naturaleza=naturaleza)


def variable(id_: str, dia: int, importe: int) -> Movimiento:
    return gasto(id_, date(2026, 12, dia), importe, Naturaleza.VARIABLE)


def fijo(id_: str, dia: int, importe: int) -> Movimiento:
    return gasto(id_, date(2026, 12, dia), importe, Naturaleza.FIJO)


def ingreso(id_: str, dia: int, importe: int) -> Movimiento:
    return movimiento(
        id_,
        fecha=date(2026, 12, dia),
        tipo=TipoMovimiento.INGRESO,
        importe_centimos=importe,
        categoria="NOMINA",
    )


# --- Días -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("hoy", "dias_del_mes", "transcurridos", "restantes"),
    [
        (date(2026, 12, 1), 31, 1, 31),  # primer día: nunca se divide entre 0
        (date(2026, 12, 7), 31, 7, 25),
        (date(2026, 12, 31), 31, 31, 1),  # último día: queda hoy
        (date(2026, 11, 30), 30, 30, 1),
        (date(2027, 2, 14), 28, 14, 15),
        (date(2028, 2, 14), 29, 14, 16),  # año bisiesto
    ],
)
def test_dias_del_mes_transcurridos_y_restantes_incluyen_hoy(
    hoy: date, dias_del_mes: int, transcurridos: int, restantes: int
) -> None:
    proyeccion = calcular_proyeccion(hoy, [])

    assert proyeccion.mes == Mes(hoy.year, hoy.month)
    assert proyeccion.hoy == hoy
    assert (proyeccion.dias_del_mes, proyeccion.dias_transcurridos, proyeccion.dias_restantes) == (
        dias_del_mes,
        transcurridos,
        restantes,
    )


# --- Sin historia ni ingresos ---------------------------------------------------------------


def test_sin_movimientos_todo_es_cero_y_no_hay_puedo_gastar() -> None:
    proyeccion = calcular_proyeccion(date(2026, 12, 7), [])

    assert proyeccion.ingresos == 0
    assert proyeccion.fijos == 0
    assert proyeccion.variables_hasta_hoy == 0
    assert proyeccion.variables_futuros == 0
    assert proyeccion.recurrentes_pendientes == 0
    assert proyeccion.proyeccion_gastos == 0
    assert proyeccion.puedo_gastar_hoy is None
    assert proyeccion.motivo_sin_puedo_gastar is MotivoSinPuedoGastar.SIN_INGRESOS


def test_sin_ingresos_hay_proyeccion_pero_no_puedo_gastar() -> None:
    """A principio de mes, antes de apuntar la nómina: nada de avisos falsos (B4)."""
    proyeccion = calcular_proyeccion(date(2026, 12, 10), [fijo("alquiler", 1, 80000)])

    assert proyeccion.proyeccion_gastos == 80000
    assert proyeccion.puedo_gastar_hoy is None
    assert proyeccion.motivo_sin_puedo_gastar is MotivoSinPuedoGastar.SIN_INGRESOS


# --- El caso típico -------------------------------------------------------------------------


def test_un_mes_tipico() -> None:
    movimientos = [
        ingreso("nomina", 1, 200000),
        fijo("alquiler", 1, 80000),
        fijo("seguro", 28, 5000),  # fijo con fecha futura: cuenta entero
        variable("super", 2, 3000),
        variable("cafe", 10, 1000),  # hoy cuenta como "hasta hoy"
        variable("cena", 20, 2500),  # futuro: se suma, no se extrapola
    ]

    proyeccion = calcular_proyeccion(date(2026, 12, 10), movimientos)

    assert proyeccion.ingresos == 200000
    assert proyeccion.fijos == 85000
    assert proyeccion.variables_hasta_hoy == 4000
    assert proyeccion.variables_futuros == 2500
    # 85000 + 4000 × 31 ÷ 10 (= 12400) + 2500
    assert proyeccion.proyeccion_gastos == 99900
    # (200000 − 85000 − 4000 − 2500) ÷ 22 = 4931,8… → 4931
    assert proyeccion.puedo_gastar_hoy == 4931
    assert proyeccion.motivo_sin_puedo_gastar is None


def test_el_primer_dia_extrapola_lo_de_hoy_a_todo_el_mes() -> None:
    movimientos = [ingreso("nomina", 1, 100000), variable("super", 1, 1500)]

    proyeccion = calcular_proyeccion(date(2026, 12, 1), movimientos)

    assert proyeccion.proyeccion_gastos == 46500  # 1500 × 31 ÷ 1
    assert proyeccion.puedo_gastar_hoy == 3177  # 98500 ÷ 31 = 3177,4…


def test_el_ultimo_dia_la_proyeccion_es_lo_gastado() -> None:
    movimientos = [ingreso("nomina", 1, 40000), variable("super", 15, 31000)]

    proyeccion = calcular_proyeccion(date(2026, 12, 31), movimientos)

    assert proyeccion.proyeccion_gastos == 31000
    assert proyeccion.puedo_gastar_hoy == 9000  # 9000 ÷ 1


def test_un_ingreso_con_fecha_futura_cuenta_entero() -> None:
    """Si la nómina se apuntó con fecha del 28, es porque se cuenta con ella (B3)."""
    proyeccion = calcular_proyeccion(date(2026, 12, 10), [ingreso("nomina", 28, 220000)])

    assert proyeccion.ingresos == 220000
    assert proyeccion.puedo_gastar_hoy == 10000  # 220000 ÷ 22


# --- Redondeo (B5) --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("importe", "esperada"),
    [
        (1, 16),  # 1 × 31 ÷ 2 = 15,5 → 16 (el ,5 se aleja del cero)
        (3, 47),  # 46,5 → 47
        (2, 31),  # exacto
    ],
)
def test_la_extrapolacion_redondea_al_centimo_con_el_medio_hacia_arriba(
    importe: int, esperada: int
) -> None:
    proyeccion = calcular_proyeccion(date(2026, 12, 2), [variable("x", 1, importe)])

    assert proyeccion.proyeccion_gastos == esperada


def test_la_extrapolacion_redondea_hacia_abajo_por_debajo_del_medio() -> None:
    # 1 × 31 ÷ 3 = 10,33… → 10
    proyeccion = calcular_proyeccion(date(2026, 12, 3), [variable("x", 1, 1)])

    assert proyeccion.proyeccion_gastos == 10


def test_puedo_gastar_negativo_se_redondea_hacia_abajo_y_no_lleva_motivo() -> None:
    """Gastar más de lo que entra: es un aviso, y el suelo nunca suaviza el déficit."""
    movimientos = [ingreso("nomina", 1, 10000), fijo("alquiler", 1, 50000)]

    proyeccion = calcular_proyeccion(date(2026, 12, 10), movimientos)

    # (10000 − 50000) ÷ 22 = −1818,18… → −1819
    assert proyeccion.puedo_gastar_hoy == -1819
    assert proyeccion.motivo_sin_puedo_gastar is None


def test_puedo_gastar_cero_exacto() -> None:
    movimientos = [ingreso("nomina", 1, 50000), fijo("alquiler", 1, 50000)]

    assert calcular_proyeccion(date(2026, 12, 10), movimientos).puedo_gastar_hoy == 0


# --- Recurrentes pendientes (B6) -----------------------------------------------------------


def test_los_recurrentes_pendientes_suman_a_la_proyeccion_y_restan_de_lo_disponible() -> None:
    movimientos = [ingreso("nomina", 1, 200000)]

    proyeccion = calcular_proyeccion(date(2026, 12, 10), movimientos, recurrentes_pendientes=22000)

    assert proyeccion.recurrentes_pendientes == 22000
    assert proyeccion.proyeccion_gastos == 22000
    assert proyeccion.puedo_gastar_hoy == 8090  # 178000 ÷ 22 = 8090,9…


@pytest.mark.parametrize("valor", [-1, True, 1.5, "100"])
def test_los_recurrentes_pendientes_son_un_entero_no_negativo(valor: object) -> None:
    with pytest.raises(ProyeccionInvalida):
        calcular_proyeccion(date(2026, 12, 10), [], recurrentes_pendientes=valor)  # type: ignore[arg-type]


# --- Datos que no encajan -------------------------------------------------------------------


def test_un_movimiento_de_otro_mes_es_un_error() -> None:
    otro_mes = gasto("x", date(2026, 11, 30), 100, Naturaleza.VARIABLE)

    with pytest.raises(MovimientoInvalido):
        calcular_proyeccion(date(2026, 12, 10), [otro_mes])


def test_el_mensaje_del_error_no_lleva_importes() -> None:
    with pytest.raises(ProyeccionInvalida) as error:
        calcular_proyeccion(date(2026, 12, 10), [], recurrentes_pendientes=-98765)

    assert "98765" not in str(error.value)
