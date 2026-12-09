"""Validación en el borde del evento que consume tickets (ADR 0024).

De `TransaccionRegistrada` solo interesa el usuario y, de la transacción, su `origen` y su
`origenId` (el ticket). No usa el lector de otro contexto: los contextos no se importan entre sí
(CLAUDE.md 3.2).

- Una transacción con otro origen no confirma nada: `None`, sin error (la regla de EventBridge
  ya filtra; esto es la defensa en profundidad).
- Lo que no cumple el contrato es `EventoNoValido`, con un motivo **sin valores**. Irá a
  reintentos y a la cola de fallidos.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from compartido.ids import es_uuid_v4

FUENTE = "finanzas.transacciones"
TIPO = "TransaccionRegistrada"
VERSIONES_ACEPTADAS = frozenset({1})
# `IdOpaco` de los contratos: ASCII imprimible, sin espacios, de 1 a 128 (y aquí, sin `#`).
_ID_OPACO = re.compile(r"[!-~]{1,128}")


class EventoNoValido(ValueError):
    """El evento no cumple el contrato."""


def leer_confirmacion(evento: Mapping[str, Any]) -> tuple[str, str] | None:
    """(usuario, id del ticket) si la transacción viene de un ticket; si no, None."""
    if evento.get("source") != FUENTE:
        raise EventoNoValido("source inesperado.")
    if evento.get("detail-type") != TIPO:
        raise EventoNoValido("detail-type inesperado.")
    detalle = evento.get("detail")
    if not isinstance(detalle, Mapping):
        raise EventoNoValido("Sin detail.")
    version = detalle.get("version")
    if type(version) is not int or version not in VERSIONES_ACEPTADAS:
        raise EventoNoValido("Versión del evento no aceptada.")
    usuario = detalle.get("usuarioId")
    if not isinstance(usuario, str) or not _ID_OPACO.fullmatch(usuario) or "#" in usuario:
        raise EventoNoValido("usuarioId no válido.")
    transaccion = detalle.get("transaccion")
    if not isinstance(transaccion, Mapping):
        raise EventoNoValido("Sin transaccion.")
    if transaccion.get("origen") != "TICKET":
        return None
    id_ticket = transaccion.get("origenId")
    if not isinstance(id_ticket, str) or not es_uuid_v4(id_ticket):
        raise EventoNoValido("origenId no es el id de un ticket.")
    return usuario, id_ticket
