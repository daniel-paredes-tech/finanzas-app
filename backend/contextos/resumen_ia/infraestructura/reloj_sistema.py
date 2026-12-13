"""Adaptador del puerto Reloj: el instante actual en UTC."""

from datetime import UTC, datetime


def ahora_utc() -> datetime:
    """Truncada a segundos: se guarda como `2026-12-01T06:00:00Z`."""
    return datetime.now(UTC).replace(microsecond=0)
