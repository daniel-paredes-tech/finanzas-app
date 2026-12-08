"""Calendario de los recurrentes: qué día del mes toca y qué días se procesan hoy (ADR 0023).

Funciones puras. La regla de los meses cortos (docs/producto.md): un recurrente con un día que
el mes no tiene (29, 30 o 31) se crea **el último día** de ese mes. Por eso, el último día de
cada mes el ejecutor procesa también los días que faltan hasta el 31.
"""

from __future__ import annotations

import calendar
from datetime import date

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
