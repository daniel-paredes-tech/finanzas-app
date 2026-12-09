"""Tests del día que procesa el ejecutor según cómo se le invoca (ADR 0023)."""

import os
from datetime import UTC, date, datetime
from typing import Any

import pytest

os.environ.setdefault("POWERTOOLS_TRACE_DISABLED", "true")
os.environ.setdefault("POWERTOOLS_METRICS_NAMESPACE", "finanzas-test")

from contextos.recurrentes.entrada.ejecutor import (  # noqa: E402
    Dia,
    InvocacionNoValida,
    dia_de_la_invocacion,
)

# 09/12/2026 a las 00:30 en Madrid (23:30 UTC del 08/12).
AHORA = datetime(2026, 12, 8, 23, 30, tzinfo=UTC)


def test_sin_campos_es_ahora_en_hora_peninsular() -> None:
    assert dia_de_la_invocacion({}, AHORA) == Dia(date(2026, 12, 9), AHORA)


def test_desde_el_scheduler_cuenta_hasta_la_hora_programada() -> None:
    dia = dia_de_la_invocacion({"programadoPara": "2026-12-15T05:00:00Z"}, AHORA)

    assert dia == Dia(date(2026, 12, 15), datetime(2026, 12, 15, 5, tzinfo=UTC))


def test_a_mano_cuenta_hasta_el_final_de_ese_dia() -> None:
    dia = dia_de_la_invocacion({"hoy": "2026-11-30"}, AHORA)

    assert dia == Dia(date(2026, 11, 30), datetime(2026, 11, 30, 23, 59, 59, tzinfo=UTC))


def test_a_mano_vale_el_dia_de_hoy_peninsular_pero_no_el_siguiente() -> None:
    assert dia_de_la_invocacion({"hoy": "2026-12-09"}, AHORA).hoy == date(2026, 12, 9)
    with pytest.raises(InvocacionNoValida):
        dia_de_la_invocacion({"hoy": "2026-12-10"}, AHORA)


@pytest.mark.parametrize(
    "evento", [{"hoy": 1}, {"otro": "x"}, ["2026-12-01"], {"hoy": "a", "b": "c"}]
)
def test_formas_no_validas(evento: Any) -> None:
    with pytest.raises(InvocacionNoValida):
        dia_de_la_invocacion(evento, AHORA)
