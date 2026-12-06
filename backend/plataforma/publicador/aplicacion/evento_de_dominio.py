"""El evento listo para el bus: el `detail` completo, con la envoltura (docs/eventos.md)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from compartido.eventos import EventoTraducido
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem


@dataclass(frozen=True, slots=True)
class EventoDeDominio:
    fuente: str
    nombre: str
    detalle: dict[str, Any]


def componer(cambio: CambioDeItem, traducido: EventoTraducido) -> EventoDeDominio:
    """Añade la envoltura (ADR 0015) a lo que tradujo el contexto dueño.

    - `idEvento`: el `eventID` del registro, el mismo en cada reintento.
    - `correlationId`: el que guardó el ítem; si no lo tiene, el `eventID`.
    - `ocurridoEn`: el del traductor (la hora de la escritura); en un borrado, la del registro.

    Los datos del traductor van después: si por error repitieran un campo de la envoltura, el
    esquema del evento (cerrado) lo dejaría ver en los tests de contrato.
    """
    envoltura: dict[str, Any] = {
        "version": traducido.version,
        "idEvento": cambio.id_registro,
        "ocurridoEn": traducido.ocurrido_en or cambio.aproximado_en,
        "correlationId": traducido.correlation_id or cambio.id_registro,
        "usuarioId": traducido.usuario_id,
    }
    return EventoDeDominio(
        fuente=traducido.fuente,
        nombre=traducido.nombre,
        detalle=envoltura | dict(traducido.datos),
    )
