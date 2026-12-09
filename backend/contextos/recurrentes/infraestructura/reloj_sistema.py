"""Adaptador del reloj: el instante UTC (el día peninsular lo calcula el handler del ejecutor)."""

from datetime import UTC, datetime


def ahora_utc() -> datetime:
    """Truncada a segundos: se guarda como `2026-12-09T10:00:00Z`."""
    return datetime.now(UTC).replace(microsecond=0)
