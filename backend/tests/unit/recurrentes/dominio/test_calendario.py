"""Tests del calendario de recurrentes: meses cortos, bisiestos e ID por mes (ADR 0023)."""

from datetime import date

import pytest

from compartido.mes import Mes
from contextos.recurrentes.dominio.calendario import (
    dias_a_procesar,
    fecha_en_el_mes,
    id_de_transaccion,
)

ID = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"


@pytest.mark.parametrize(
    ("dia", "mes", "fecha"),
    [
        (1, Mes(2026, 12), date(2026, 12, 1)),
        (31, Mes(2026, 12), date(2026, 12, 31)),
        (31, Mes(2026, 11), date(2026, 11, 30)),  # meses de 30 días
        (30, Mes(2026, 11), date(2026, 11, 30)),
        (31, Mes(2027, 2), date(2027, 2, 28)),  # febrero normal
        (29, Mes(2027, 2), date(2027, 2, 28)),
        (28, Mes(2027, 2), date(2027, 2, 28)),
        (31, Mes(2028, 2), date(2028, 2, 29)),  # febrero bisiesto
        (29, Mes(2028, 2), date(2028, 2, 29)),
        (30, Mes(2100, 2), date(2100, 2, 28)),  # 2100 no es bisiesto (divisible entre 100)
        (30, Mes(2000, 2), date(2000, 2, 29)),  # 2000 sí (divisible entre 400)
    ],
)
def test_fecha_en_el_mes(dia: int, mes: Mes, fecha: date) -> None:
    assert fecha_en_el_mes(dia, mes) == fecha


@pytest.mark.parametrize("dia", [0, 32, -1])
def test_dia_fuera_de_rango(dia: int) -> None:
    with pytest.raises(ValueError):
        fecha_en_el_mes(dia, Mes(2026, 12))


@pytest.mark.parametrize(
    ("hoy", "dias"),
    [
        (date(2026, 12, 15), [15]),
        (date(2026, 12, 30), [30]),  # no es el último: el 31 se procesa mañana
        (date(2026, 12, 31), [31]),
        (date(2026, 11, 30), [30, 31]),  # último de un mes de 30 días
        (date(2026, 11, 29), [29]),
        (date(2027, 2, 28), [28, 29, 30, 31]),  # último de febrero normal
        (date(2028, 2, 28), [28]),  # en bisiesto, el 28 aún no es el último
        (date(2028, 2, 29), [29, 30, 31]),
    ],
)
def test_dias_a_procesar(hoy: date, dias: list[int]) -> None:
    assert dias_a_procesar(hoy) == dias


def test_cada_dia_se_procesa_una_sola_vez_en_un_anio() -> None:
    """En 2027 cada recurrente aparece exactamente una vez al mes, sea cual sea su día."""
    vistos: dict[tuple[int, int], int] = {}
    hoy = date(2027, 1, 1)
    while hoy.year == 2027:
        for dia in dias_a_procesar(hoy):
            vistos[(hoy.month, dia)] = vistos.get((hoy.month, dia), 0) + 1
        hoy = date.fromordinal(hoy.toordinal() + 1)

    assert all(vistos.get((mes, dia)) == 1 for mes in range(1, 13) for dia in range(1, 32))


def test_id_de_transaccion() -> None:
    assert id_de_transaccion(ID, Mes(2026, 12)) == f"REC-{ID}-2026-12"
