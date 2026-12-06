"""Los parámetros de query de la API de informes, validados en el borde."""

from __future__ import annotations

from compartido.mes import Mes, MesInvalido
from compartido.peticion_http import PeticionInvalida
from contextos.informes.aplicacion.obtener_evolucion import MESES_MAXIMOS

MESES_POR_DEFECTO = 6


def mes_de_query(nombre: str, texto: str | None) -> Mes:
    try:
        return Mes.desde_texto(texto)
    except MesInvalido as error:
        raise PeticionInvalida((nombre, str(error))) from None


def meses_de_query(texto: str | None) -> int:
    if texto is None:
        return MESES_POR_DEFECTO
    # Solo cifras: int() aceptaría " 6", "+6" o "٦" (cifras de otros alfabetos).
    if not (texto.isascii() and texto.isdigit()) or not 1 <= int(texto) <= MESES_MAXIMOS:
        raise PeticionInvalida(("meses", f"Debe ser un número entero de 1 a {MESES_MAXIMOS}."))
    return int(texto)
