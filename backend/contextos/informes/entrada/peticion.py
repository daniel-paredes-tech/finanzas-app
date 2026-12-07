"""Los parámetros de query de la API de informes, validados en el borde."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta

from compartido.mes import Mes, MesInvalido
from compartido.peticion_http import PeticionInvalida
from contextos.informes.aplicacion.obtener_evolucion import MESES_MAXIMOS

MESES_POR_DEFECTO = 6


def mes_de_query(nombre: str, texto: str | None) -> Mes:
    try:
        return Mes.desde_texto(texto)
    except MesInvalido as error:
        raise PeticionInvalida((nombre, str(error))) from None


def comprobar_rango(hasta: Mes, meses: int) -> None:
    """El primer mes del rango también tiene que existir (con `hasta=0001-03&meses=24`, no)."""
    try:
        hasta.desplazar(-(meses - 1))
    except MesInvalido:
        raise PeticionInvalida(("hasta", "El rango empieza antes del año 1.")) from None


def meses_de_query(texto: str | None) -> int:
    if texto is None:
        return MESES_POR_DEFECTO
    # Solo cifras: int() aceptaría " 6", "+6" o "٦" (cifras de otros alfabetos).
    if not (texto.isascii() and texto.isdigit()) or not 1 <= int(texto) <= MESES_MAXIMOS:
        raise PeticionInvalida(("meses", f"Debe ser un número entero de 1 a {MESES_MAXIMOS}."))
    return int(texto)


_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
# Las zonas horarias van de UTC−12 a UTC+14: la fecha local está a un día como mucho de la UTC.
_MARGEN = timedelta(days=1)


def hoy_de_query(texto: str | None, ahora: datetime) -> date:
    """La fecha local del cliente (ADR 0021, B2): `AAAA-MM-DD` y a ±1 día de la fecha UTC."""
    error = ("hoy", "Debe ser la fecha de hoy con el formato AAAA-MM-DD.")
    # date.fromisoformat aceptaría también "20261210" o "2026-W50-4".
    if texto is None or not _FECHA.fullmatch(texto):
        raise PeticionInvalida(error)
    try:
        hoy = date.fromisoformat(texto)
    except ValueError:
        raise PeticionInvalida(error) from None
    dia_utc = ahora.astimezone(UTC).date()
    if not dia_utc - _MARGEN <= hoy <= dia_utc + _MARGEN:
        raise PeticionInvalida(error)
    return hoy
