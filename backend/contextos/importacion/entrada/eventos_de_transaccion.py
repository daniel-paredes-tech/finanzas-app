"""Validación en el borde de los eventos de transacción que consume el proyector de huellas
(ADR 0020, E8). Importacion tiene su propio lector: los contextos no se importan entre sí.

Solo lee lo que necesita: el usuario y, de cada transacción, id, fecha, versión, tipo, importe
y origen. Una transacción **importada** no deja huella (`None`, sin error): la huella sirve para
comparar con lo que no vino del banco. Lo que no cumple el contrato es `EventoNoValido`, con un
motivo **sin valores**.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from contextos.importacion.aplicacion.cambio_de_transaccion import (
    CambioDeHuella,
    HuellaEliminada,
    HuellaModificada,
    HuellaRegistrada,
)
from contextos.importacion.dominio.errores import HuellaInvalida
from contextos.importacion.dominio.huella import Huella

FUENTE = "finanzas.transacciones"
VERSIONES_ACEPTADAS = frozenset({1})
_ID_OPACO = re.compile(r"[!-~]{1,128}")
_FECHA = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class EventoNoValido(ValueError):
    """El evento no cumple el contrato. Irá a reintentos y a la cola de fallidos."""


def leer_cambio(evento: Mapping[str, Any]) -> tuple[str, CambioDeHuella] | None:
    if evento.get("source") != FUENTE:
        raise EventoNoValido("source inesperado.")
    detalle = evento.get("detail")
    if not isinstance(detalle, Mapping):
        raise EventoNoValido("Sin detail.")
    version = detalle.get("version")
    if type(version) is not int or version not in VERSIONES_ACEPTADAS:
        raise EventoNoValido("Versión del evento no aceptada.")
    usuario = detalle.get("usuarioId")
    if not isinstance(usuario, str) or not _ID_OPACO.fullmatch(usuario) or "#" in usuario:
        raise EventoNoValido("usuarioId no válido.")

    match evento.get("detail-type"):
        case "TransaccionRegistrada" | "TransaccionEliminada" as tipo:
            transaccion = _transaccion(detalle, "transaccion")
            if _importada(transaccion):
                return None
            huella = _huella(transaccion)
            cambio: CambioDeHuella = (
                HuellaRegistrada(huella)
                if tipo == "TransaccionRegistrada"
                else HuellaEliminada(huella)
            )
        case "TransaccionModificada":
            antes, despues = _transaccion(detalle, "antes"), _transaccion(detalle, "despues")
            if _importada(despues):
                return None
            vieja, nueva = _huella(antes), _huella(despues)
            # Una edición no cambia la fecha ni el id (ADR 0002): si no, el evento está mal.
            if (vieja.id_transaccion, vieja.fecha) != (nueva.id_transaccion, nueva.fecha):
                raise EventoNoValido("Modificada con otro id u otra fecha.")
            cambio = HuellaModificada(vieja, nueva)
        case _:
            raise EventoNoValido("detail-type inesperado.")
    return usuario, cambio


def _transaccion(detalle: Mapping[str, Any], campo: str) -> Mapping[str, Any]:
    transaccion = detalle.get(campo)
    if not isinstance(transaccion, Mapping):
        raise EventoNoValido(f"Sin {campo}.")
    return transaccion


def _importada(transaccion: Mapping[str, Any]) -> bool:
    return transaccion.get("origen") == "IMPORTACION"


def _huella(transaccion: Mapping[str, Any]) -> Huella:
    fecha = transaccion.get("fecha")
    importe = transaccion.get("importeCentimos")
    tipo = transaccion.get("tipo")
    if not isinstance(fecha, str) or not _FECHA.fullmatch(fecha):
        raise EventoNoValido("fecha no válida.")
    if type(importe) is not int or importe < 1 or tipo not in ("GASTO", "INGRESO"):
        raise EventoNoValido("importe o tipo no válidos.")
    try:
        return Huella(
            id_transaccion=transaccion.get("id"),  # type: ignore[arg-type]
            fecha=date.fromisoformat(fecha),
            importe_con_signo=-importe if tipo == "GASTO" else importe,
            version_tx=transaccion.get("version"),  # type: ignore[arg-type]
        )
    except (HuellaInvalida, ValueError):
        raise EventoNoValido("transaccion no válida.") from None
