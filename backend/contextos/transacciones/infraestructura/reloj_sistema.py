"""Adaptador del puerto Reloj: la hora del sistema en UTC, truncada a segundos.

Truncada porque los instantes se guardan con el formato `2026-12-03T10:00:00Z`
(docs/modelo-datos.md): así lo que se lee es exactamente lo que se escribió.
"""

from datetime import UTC, datetime


def ahora_utc() -> datetime:
    return datetime.now(UTC).replace(microsecond=0)
