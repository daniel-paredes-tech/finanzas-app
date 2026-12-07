"""Validación en el borde de los eventos que consume el contador de usos (ADR 0018).

Plantillas lee solo lo que necesita de `TransaccionRegistrada` y `TransaccionEliminada`: el
usuario y, de la transacción, su `id`, su `version`, su `origen` y su `origenId` (la plantilla).
No usa el lector de informes: los contextos no se importan entre sí (CLAUDE.md 3.2).

- Una transacción con otro origen, o una `TransaccionModificada`, no es un uso: `None`, sin
  error (la regla de EventBridge ya filtra; esto es la defensa en profundidad).
- Lo que no cumple el contrato es `EventoNoValido`, con un motivo **sin valores**. Irá a
  reintentos y a la cola de fallidos.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from contextos.plantillas.aplicacion.actualizar_usos_de_plantilla import (
    CambioDeUso,
    UsoEliminado,
    UsoRegistrado,
)
from contextos.plantillas.dominio.errores import UsoInvalido
from contextos.plantillas.dominio.uso import UsoDePlantilla

FUENTE = "finanzas.transacciones"
VERSIONES_ACEPTADAS = frozenset({1})
_TIPOS = {"TransaccionRegistrada", "TransaccionModificada", "TransaccionEliminada"}
# `IdOpaco` de los contratos: ASCII imprimible, sin espacios, de 1 a 128 (y aquí, sin `#`).
_ID_OPACO = re.compile(r"[!-~]{1,128}")


class EventoNoValido(ValueError):
    """El evento no cumple el contrato."""


def leer_uso(evento: Mapping[str, Any]) -> tuple[str, CambioDeUso] | None:
    if evento.get("source") != FUENTE:
        raise EventoNoValido("source inesperado.")
    tipo = evento.get("detail-type")
    if tipo not in _TIPOS:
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
    if tipo == "TransaccionModificada":
        return None

    transaccion = detalle.get("transaccion")
    if not isinstance(transaccion, Mapping):
        raise EventoNoValido("Sin transaccion.")
    if transaccion.get("origen") != "PLANTILLA":
        return None
    try:
        uso = UsoDePlantilla(
            id_plantilla=transaccion.get("origenId"),  # type: ignore[arg-type]
            id_transaccion=transaccion.get("id"),  # type: ignore[arg-type]
            version_tx=transaccion.get("version"),  # type: ignore[arg-type]
        )
    except UsoInvalido as error:
        raise EventoNoValido(str(error)) from None
    cambio: CambioDeUso = (
        UsoRegistrado(uso) if tipo == "TransaccionRegistrada" else UsoEliminado(uso)
    )
    return usuario, cambio
