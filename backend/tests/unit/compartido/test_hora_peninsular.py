"""Tests de la fecha en la España peninsular a partir de un instante UTC (ADR 0023)."""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from compartido.hora_peninsular import fecha_peninsular


@pytest.mark.parametrize(
    ("instante_utc", "fecha"),
    [
        # Invierno (UTC+1): las 23:00 UTC ya son el día siguiente.
        (datetime(2026, 12, 31, 22, 59, tzinfo=UTC), date(2026, 12, 31)),
        (datetime(2026, 12, 31, 23, 0, tzinfo=UTC), date(2027, 1, 1)),
        # Verano (UTC+2): las 22:00 UTC ya son el día siguiente.
        (datetime(2026, 7, 31, 21, 59, tzinfo=UTC), date(2026, 7, 31)),
        (datetime(2026, 7, 31, 22, 0, tzinfo=UTC), date(2026, 8, 1)),
        # 2026: el horario de verano va del 29/03 01:00 UTC al 25/10 01:00 UTC.
        (datetime(2026, 3, 29, 0, 59, tzinfo=UTC), date(2026, 3, 29)),  # 01:59 +1
        (datetime(2026, 3, 29, 1, 0, tzinfo=UTC), date(2026, 3, 29)),  # 03:00 +2
        (datetime(2026, 3, 28, 22, 30, tzinfo=UTC), date(2026, 3, 28)),  # 23:30 +1
        (datetime(2026, 10, 24, 22, 30, tzinfo=UTC), date(2026, 10, 25)),  # 00:30 +2
        (datetime(2026, 10, 25, 23, 30, tzinfo=UTC), date(2026, 10, 26)),  # 00:30 +1
        (datetime(2026, 10, 25, 22, 30, tzinfo=UTC), date(2026, 10, 25)),  # 23:30 +1
    ],
)
def test_fecha_peninsular(instante_utc: datetime, fecha: date) -> None:
    assert fecha_peninsular(instante_utc) == fecha


def test_acepta_un_instante_en_otra_zona() -> None:
    nueva_york = timezone(timedelta(hours=-5))

    assert fecha_peninsular(datetime(2026, 12, 31, 18, 0, tzinfo=nueva_york)) == date(2027, 1, 1)


def test_sin_zona_es_un_error() -> None:
    with pytest.raises(ValueError, match="zona"):
        fecha_peninsular(datetime(2026, 12, 31, 12, 0))
