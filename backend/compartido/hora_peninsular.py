"""La fecha en la España peninsular (Europe/Madrid) a partir de un instante (ADR 0023).

Pieza de calendario, no de negocio, como `mes.py`. ¿Por qué no `zoneinfo`? El runtime de
Python de Lambda no garantiza la base de datos de zonas horarias del sistema, y las Lambdas no
empaquetan dependencias (ADR 0010), así que tampoco `tzdata`. La regla de la UE es fija y
corta: horario de verano (UTC+2) desde el último domingo de marzo a la 01:00 UTC hasta el
último domingo de octubre a la 01:00 UTC; el resto del año, UTC+1.

Si la UE suprime el cambio de hora, se cambia aquí y en sus tests.
"""

from datetime import UTC, date, datetime, timedelta


def fecha_peninsular(instante: datetime) -> date:
    if instante.tzinfo is None or instante.utcoffset() is None:
        raise ValueError("El instante debe llevar zona horaria.")
    utc = instante.astimezone(UTC)
    desfase = timedelta(hours=2 if _en_horario_de_verano(utc) else 1)
    return (utc + desfase).date()


def _en_horario_de_verano(utc: datetime) -> bool:
    inicio = _ultimo_domingo(utc.year, 3)
    fin = _ultimo_domingo(utc.year, 10)
    return inicio <= utc < fin


def _ultimo_domingo(anio: int, mes: int) -> datetime:
    """El último domingo del mes, a la 01:00 UTC (la hora del cambio en toda la UE)."""
    ultimo_dia = date(anio, mes + 1, 1) - timedelta(days=1)
    domingo = ultimo_dia - timedelta(days=(ultimo_dia.weekday() - 6) % 7)
    return datetime(domingo.year, domingo.month, domingo.day, 1, tzinfo=UTC)
