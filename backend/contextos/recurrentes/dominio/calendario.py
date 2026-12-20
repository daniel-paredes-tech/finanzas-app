"""Calendario de los recurrentes: qué día del mes toca y qué días se procesan hoy (ADR 0023).

Funciones puras. La regla de los meses cortos (docs/producto.md): un recurrente con un día que
el mes no tiene (29, 30 o 31) se crea **el último día** de ese mes. Por eso, el último día de
cada mes el ejecutor procesa también los días que faltan hasta el 31.

También decide qué día procesa el ejecutor según cómo se le invoca (H-06): el Scheduler
(`programadoPara`, la hora programada, no la de ejecución: un reintento pasada la medianoche
procesa el día que tocaba), a mano (`hoy`) y sin campos (ahora).
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import UTC, date, datetime, time

from compartido.hora_peninsular import fecha_peninsular
from compartido.mes import Mes

DIA_MINIMO = 1
DIA_MAXIMO = 31


def fecha_en_el_mes(dia_del_mes: int, mes: Mes) -> date:
    """La fecha en que toca en `mes`: su día o, si el mes es más corto, el último."""
    if type(dia_del_mes) is not int or not DIA_MINIMO <= dia_del_mes <= DIA_MAXIMO:
        raise ValueError("El día del mes debe estar entre 1 y 31.")
    return date(mes.anio, mes.numero, min(dia_del_mes, _dias_del_mes(mes)))


def dias_a_procesar(hoy: date) -> list[int]:
    """Los `diaDelMes` cuyo movimiento toca hoy: el de hoy y, si es el último, hasta el 31."""
    if hoy.day < _dias_del_mes(Mes.de_fecha(hoy)):
        return [hoy.day]
    return list(range(hoy.day, DIA_MAXIMO + 1))


def id_de_transaccion(id_recurrente: str, mes: Mes) -> str:
    """El ID determinista de su transacción de ese mes (ADR 0005): `REC-<id>-<YYYY-MM>`."""
    return f"REC-{id_recurrente}-{mes}"


def _dias_del_mes(mes: Mes) -> int:
    return calendar.monthrange(mes.anio, mes.numero)[1]


class InvocacionNoValida(ValueError):
    """La invocación manual trae campos que no se entienden."""


@dataclass(frozen=True, slots=True)
class Dia:
    """El día que se procesa (fecha peninsular) y el instante hasta el que cuenta un recurrente:
    uno creado después no se genera ese día (revisión de seguridad de la etapa 7, R1)."""

    hoy: date
    creado_hasta: datetime


_ADMITIDO = 'Se admite {"programadoPara": "<instante>"} o {"hoy": "<fecha>"}.'


def dia_de_la_invocacion(evento: object, ahora: datetime | None = None) -> Dia:
    """De `programadoPara` (Scheduler), de `hoy` (manual) o de ahora (sin campos).

    - `programadoPara`: su fecha peninsular, y cuentan los creados hasta ese instante.
    - `hoy`: cuentan los creados hasta el final de ese día (UTC). Nunca posterior a hoy: una
      fecha futura por error dejaría marcado un mes que aún no ha llegado.
    """
    ahora = ahora or datetime.now(UTC)
    if not evento:
        return Dia(fecha_peninsular(ahora), ahora)
    if (
        not isinstance(evento, dict)
        or len(evento) != 1
        or not isinstance(valor := next(iter(evento.values())), str)
    ):
        raise InvocacionNoValida(_ADMITIDO)
    if "programadoPara" in evento:
        try:
            instante = datetime.fromisoformat(valor)
            return Dia(fecha_peninsular(instante), instante.astimezone(UTC))
        except ValueError:
            raise InvocacionNoValida("programadoPara debe ser un instante con zona.") from None
    if "hoy" in evento:
        try:
            hoy = date.fromisoformat(valor)
        except ValueError:
            raise InvocacionNoValida("hoy debe ser una fecha YYYY-MM-DD.") from None
        if hoy > fecha_peninsular(ahora):
            raise InvocacionNoValida("hoy no puede ser posterior a la fecha de hoy.")
        return Dia(hoy, datetime.combine(hoy, time(23, 59, 59), tzinfo=UTC))
    raise InvocacionNoValida(_ADMITIDO)
