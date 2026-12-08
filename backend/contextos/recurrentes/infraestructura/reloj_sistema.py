"""Adaptadores del tiempo: el instante UTC y la fecha peninsular de hoy (decisión D5)."""

from datetime import UTC, date, datetime

from compartido.hora_peninsular import fecha_peninsular


def ahora_utc() -> datetime:
    """Truncada a segundos: se guarda como `2026-12-09T10:00:00Z`."""
    return datetime.now(UTC).replace(microsecond=0)


def hoy_peninsular() -> date:
    return fecha_peninsular(datetime.now(UTC))
