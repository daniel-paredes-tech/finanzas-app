"""Adaptadores de los puertos del tiempo: el instante UTC y el mes peninsular (decisión D5)."""

from datetime import UTC, datetime

from compartido.hora_peninsular import fecha_peninsular
from compartido.mes import Mes


def ahora_utc() -> datetime:
    """Truncada a segundos: se guarda como `2026-12-08T10:00:00Z`."""
    return datetime.now(UTC).replace(microsecond=0)


def mes_actual_peninsular() -> Mes:
    return Mes.de_fecha(fecha_peninsular(datetime.now(UTC)))
