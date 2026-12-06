"""Adaptador del puerto Reloj: la hora del sistema en UTC, truncada a segundos."""

from datetime import UTC, datetime


def ahora_utc() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)
