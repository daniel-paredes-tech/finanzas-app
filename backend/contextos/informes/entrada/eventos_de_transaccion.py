"""Validación en el borde de los eventos de transacción que consume informes (ADR 0017).

Convierte el evento de EventBridge en un `CambioDeTransaccion`. Acepta las versiones de
`VERSIONES_ACEPTADAS`: la actual y, cuando exista, la anterior (CLAUDE.md 3.4). Lo que no
cuadra es `EventoNoValido`, con un motivo **sin valores** (pueden ser importes).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from compartido.ids import es_sub
from contextos.informes.aplicacion.cambio_de_transaccion import (
    CambioDeTransaccion,
    Eliminada,
    Modificada,
    Registrada,
    TransaccionRecibida,
)
from contextos.informes.dominio.errores import MovimientoInvalido
from contextos.informes.dominio.etiqueta import validar_etiqueta
from contextos.informes.dominio.movimiento import Movimiento, Naturaleza, TipoMovimiento

FUENTE = "finanzas.transacciones"
VERSIONES_ACEPTADAS = frozenset({1})
# `IdOpaco` del contrato (comun.v1.json): ASCII imprimible, sin espacios, de 1 a 128. Con él se
# construye la clave `USER#<usuarioId>`: un `#` o un espacio crearía particiones basura.
_ID_OPACO = re.compile(r"[!-~]{1,128}")


class EventoNoValido(ValueError):
    """El evento no cumple el contrato. Irá a reintentos y a la cola de fallidos."""


def leer_cambio(evento: Mapping[str, Any]) -> tuple[str, CambioDeTransaccion]:
    """El usuario y el cambio que trae el evento."""
    if evento.get("source") != FUENTE:
        raise EventoNoValido("source inesperado.")
    detalle = evento.get("detail")
    if not isinstance(detalle, Mapping):
        raise EventoNoValido("Sin detail.")
    version = detalle.get("version")
    if type(version) is not int or version not in VERSIONES_ACEPTADAS:
        raise EventoNoValido("Versión del evento no aceptada.")
    usuario = detalle.get("usuarioId")
    if not isinstance(usuario, str) or not es_sub(usuario):
        raise EventoNoValido("usuarioId no válido.")

    match evento.get("detail-type"):
        case "TransaccionRegistrada":
            cambio: CambioDeTransaccion = Registrada(_transaccion(detalle, "transaccion"))
        case "TransaccionModificada":
            antes, despues = _transaccion(detalle, "antes"), _transaccion(detalle, "despues")
            # Una edición no cambia la fecha ni el id (ADR 0002): si no, el evento está mal.
            if (antes.movimiento.id, antes.movimiento.fecha) != (
                despues.movimiento.id,
                despues.movimiento.fecha,
            ):
                raise EventoNoValido("antes y despues no son el mismo movimiento.")
            cambio = Modificada(antes, despues)
        case "TransaccionEliminada":
            cambio = Eliminada(_transaccion(detalle, "transaccion"))
        case _:
            raise EventoNoValido("detail-type inesperado.")
    return usuario, cambio


def id_evento_para_log(evento: object) -> str | None:
    """El `idEvento`, para registrarlo, solo si tiene la forma del contrato: nunca falla, y un
    evento mal formado no mete en los logs lo que quiera."""
    detalle = evento.get("detail") if isinstance(evento, Mapping) else None
    id_evento = detalle.get("idEvento") if isinstance(detalle, Mapping) else None
    return id_evento if isinstance(id_evento, str) and _ID_OPACO.fullmatch(id_evento) else None


def _transaccion(detalle: Mapping[str, Any], campo: str) -> TransaccionRecibida:
    datos = detalle.get(campo)
    if not isinstance(datos, Mapping):
        raise EventoNoValido(f"Falta {campo}.")
    try:
        naturaleza = datos.get("naturalezaGasto")
        etiquetas = datos.get("etiquetas", [])
        if not isinstance(etiquetas, list) or not all(isinstance(e, str) for e in etiquetas):
            raise ValueError("etiquetas")
        movimiento = Movimiento(
            id=datos["id"],
            fecha=date.fromisoformat(datos["fecha"]),
            version=datos["version"],
            tipo=TipoMovimiento(datos["tipo"]),
            importe_centimos=datos["importeCentimos"],
            categoria=datos["categoria"],
            metodo_pago=datos["metodoPago"],
            naturaleza=None if naturaleza is None else Naturaleza(naturaleza),
        )
        # Sin repetidas (el contrato ya lo exige) y con la forma que admite la clave TAG#.
        return TransaccionRecibida(
            movimiento, tuple(dict.fromkeys(validar_etiqueta(e) for e in etiquetas))
        )
    except (KeyError, TypeError, ValueError, MovimientoInvalido) as error:
        raise EventoNoValido(f"{campo} no válida ({type(error).__name__}).") from None
