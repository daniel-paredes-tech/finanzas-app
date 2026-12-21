"""Adaptador del reloj: la hora real, en UTC."""

from datetime import UTC, datetime


def ahora_utc() -> datetime:
    return datetime.now(UTC)
