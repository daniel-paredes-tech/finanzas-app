"""El día que procesa el ejecutor según cómo se le invoca (ADR 0023; auditoría H-06).

La regla vive en `recurrentes/dominio/calendario.py` (no en el handler): se prueba sin mocks, solo
con fechas. Tres formas de invocación: el Scheduler (`programadoPara`), a mano (`hoy`) y sin
campos (ahora).
"""

from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any

import pytest

from contextos.recurrentes.dominio.calendario import (
    Dia,
    InvocacionNoValida,
    dia_de_la_invocacion,
)

# 09/12/2026 a las 00:30 en Madrid (23:30 UTC del 08/12).
AHORA = datetime(2026, 12, 8, 23, 30, tzinfo=UTC)


def _utc(anio: int, mes: int, dia: int, hora: int = 0, minuto: int = 0, seg: int = 0) -> datetime:
    return datetime(anio, mes, dia, hora, minuto, seg, tzinfo=UTC)


# --- Las tres formas ----------------------------------------------------------------------


def test_sin_campos_es_ahora_en_hora_peninsular() -> None:
    assert dia_de_la_invocacion({}, AHORA) == Dia(date(2026, 12, 9), AHORA)


def test_sin_evento_es_lo_mismo_que_sin_campos() -> None:
    assert dia_de_la_invocacion(None, AHORA) == Dia(date(2026, 12, 9), AHORA)


def test_sin_ahora_usa_el_reloj_y_devuelve_un_instante_con_zona() -> None:
    dia = dia_de_la_invocacion({})

    assert dia.creado_hasta.tzinfo is not None
    assert abs(datetime.now(UTC) - dia.creado_hasta) < timedelta(minutes=1)


def test_desde_el_scheduler_cuenta_hasta_la_hora_programada() -> None:
    dia = dia_de_la_invocacion({"programadoPara": "2026-12-15T05:00:00Z"}, AHORA)

    assert dia == Dia(date(2026, 12, 15), _utc(2026, 12, 15, 5))


def test_a_mano_cuenta_hasta_el_final_de_ese_dia() -> None:
    dia = dia_de_la_invocacion({"hoy": "2026-11-30"}, AHORA)

    assert dia == Dia(date(2026, 11, 30), _utc(2026, 11, 30, 23, 59, 59))


def test_a_mano_vale_el_dia_de_hoy_peninsular_pero_no_el_siguiente() -> None:
    assert dia_de_la_invocacion({"hoy": "2026-12-09"}, AHORA).hoy == date(2026, 12, 9)
    with pytest.raises(InvocacionNoValida):
        dia_de_la_invocacion({"hoy": "2026-12-10"}, AHORA)


# --- Fin de mes y meses cortos -----------------------------------------------------------


def test_el_ultimo_dia_de_diciembre_programado_a_las_6_es_el_31() -> None:
    dia = dia_de_la_invocacion({"programadoPara": "2026-12-31T05:00:00Z"}, _utc(2027, 1, 2))

    assert dia.hoy == date(2026, 12, 31)


def test_las_23_30_utc_del_31_cuentan_como_el_1_del_mes_siguiente() -> None:
    """Cambio de mes: las 23:30 UTC del 31/01 son las 00:30 del 01/02 en Madrid."""
    dia = dia_de_la_invocacion({"programadoPara": "2027-01-31T23:30:00Z"}, _utc(2027, 2, 2))

    assert dia.hoy == date(2027, 2, 1)


def test_el_ultimo_dia_de_febrero_de_un_ano_normal_y_de_uno_bisiesto() -> None:
    normal = dia_de_la_invocacion({"hoy": "2027-02-28"}, _utc(2027, 3, 1, 12))
    bisiesto = dia_de_la_invocacion({"hoy": "2028-02-29"}, _utc(2028, 3, 1, 12))

    assert normal.hoy == date(2027, 2, 28)
    assert bisiesto.hoy == date(2028, 2, 29)


@pytest.mark.parametrize("hoy", ["2027-02-29", "2026-04-31", "2026-13-01", "2026-12-00"])
def test_una_fecha_que_no_existe_es_una_invocacion_no_valida(hoy: str) -> None:
    with pytest.raises(InvocacionNoValida):
        dia_de_la_invocacion({"hoy": hoy}, _utc(2027, 6, 1))


# --- Cambio de hora ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("programado", "fecha_peninsular"),
    [
        # Último domingo de marzo (29/03/2026): a la 01:00 UTC se pasa de UTC+1 a UTC+2.
        ("2026-03-28T22:59:00Z", date(2026, 3, 28)),  # 23:59 en Madrid
        ("2026-03-28T23:00:00Z", date(2026, 3, 29)),  # 00:00 en Madrid
        ("2026-03-29T23:30:00Z", date(2026, 3, 30)),  # ya UTC+2: 01:30 del 30
        # Último domingo de octubre (25/10/2026): a la 01:00 UTC se pasa de UTC+2 a UTC+1.
        ("2026-10-24T21:59:00Z", date(2026, 10, 24)),  # 23:59 en Madrid (UTC+2)
        ("2026-10-24T22:00:00Z", date(2026, 10, 25)),  # 00:00 en Madrid (UTC+2)
        ("2026-10-25T22:59:00Z", date(2026, 10, 25)),  # 23:59 en Madrid (UTC+1)
        ("2026-10-25T23:00:00Z", date(2026, 10, 26)),  # 00:00 en Madrid (UTC+1)
    ],
)
def test_la_fecha_peninsular_respeta_el_cambio_de_hora(
    programado: str, fecha_peninsular: date
) -> None:
    dia = dia_de_la_invocacion({"programadoPara": programado}, _utc(2027, 1, 1))

    assert dia.hoy == fecha_peninsular


def test_un_instante_con_otro_desfase_se_convierte_a_utc_para_el_limite_de_creacion() -> None:
    dia = dia_de_la_invocacion({"programadoPara": "2026-12-15T06:00:00+01:00"}, AHORA)

    assert dia == Dia(date(2026, 12, 15), _utc(2026, 12, 15, 5))
    assert dia.creado_hasta.utcoffset() == timedelta(0)


def test_el_limite_de_creacion_de_ahora_conserva_el_instante() -> None:
    madrid = timezone(timedelta(hours=1))
    ahora = datetime(2026, 12, 9, 0, 30, tzinfo=madrid)  # el mismo instante que AHORA

    dia = dia_de_la_invocacion({}, ahora)

    assert dia.hoy == date(2026, 12, 9)
    assert dia.creado_hasta == AHORA


# --- Formas no válidas ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "evento",
    [
        {"hoy": 1},
        {"hoy": None},
        {"hoy": True},
        {"otro": "x"},
        ["2026-12-01"],
        "2026-12-01",
        {"hoy": "a", "b": "c"},
        {"hoy": "2026-12-01", "programadoPara": "2026-12-01T05:00:00Z"},
    ],
)
def test_formas_no_validas(evento: Any) -> None:
    with pytest.raises(InvocacionNoValida):
        dia_de_la_invocacion(evento, AHORA)


@pytest.mark.parametrize("programado", ["2026-12-15T05:00:00", "mañana", "", "2026-12-15"])
def test_programado_para_sin_zona_o_ilegible_no_es_valido(programado: str) -> None:
    with pytest.raises(InvocacionNoValida):
        dia_de_la_invocacion({"programadoPara": programado}, AHORA)


@pytest.mark.parametrize("hoy", ["", "hoy", "09/12/2026", "2026-12-9"])
def test_hoy_ilegible_no_es_valido(hoy: str) -> None:
    with pytest.raises(InvocacionNoValida):
        dia_de_la_invocacion({"hoy": hoy}, AHORA)


def test_el_mensaje_de_error_no_repite_el_valor_recibido() -> None:
    with pytest.raises(InvocacionNoValida) as error:
        dia_de_la_invocacion({"hoy": "valor-secreto"}, AHORA)

    assert "valor-secreto" not in str(error.value)
