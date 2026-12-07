"""El reloj real: la hora actual en UTC."""

from datetime import UTC, datetime


def ahora_utc() -> datetime:
    return datetime.now(UTC)
