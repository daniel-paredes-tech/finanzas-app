"""El mes que se resume: el anterior al de hoy en la España peninsular (ADR 0026)."""

from datetime import date

import pytest

from compartido.mes import Mes
from contextos.resumen_ia.dominio.mes_a_resumir import mes_a_resumir


@pytest.mark.parametrize(
    ("hoy", "mes"),
    [
        (date(2026, 12, 1), Mes(2026, 11)),
        (date(2026, 12, 31), Mes(2026, 11)),
        (date(2027, 1, 1), Mes(2026, 12)),  # cambio de año
        (date(2027, 3, 1), Mes(2027, 2)),
    ],
)
def test_el_mes_anterior(hoy: date, mes: Mes) -> None:
    assert mes_a_resumir(hoy) == mes
