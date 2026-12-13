"""Caducidad (TTL) de la copia y la marca de un mes: el día 1 del tercer mes siguiente, también
cuando se cruza el año (revisión de arquitectura de la etapa 9, R5)."""

from datetime import UTC, datetime

import pytest

from compartido.mes import Mes
from contextos.resumen_ia.infraestructura.caducidad import expira_en


@pytest.mark.parametrize(
    ("mes", "caduca"),
    [
        (Mes(2026, 10), datetime(2027, 1, 1, tzinfo=UTC)),
        (Mes(2026, 11), datetime(2027, 2, 1, tzinfo=UTC)),
        (Mes(2026, 12), datetime(2027, 3, 1, tzinfo=UTC)),
    ],
)
def test_el_dia_1_del_tercer_mes_siguiente(mes: Mes, caduca: datetime) -> None:
    assert expira_en(mes) == int(caduca.timestamp())
