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

    Si los datos del traductor repitieran un campo de la envoltura, lo pisarían en silencio (y
    el esquema no lo vería: seguiría siendo un campo válido). Por eso es un error.
    """
    envoltura: dict[str, Any] = {
        "version": traducido.version,
        "idEvento": cambio.id_registro,
        "ocurridoEn": traducido.ocurrido_en or cambio.aproximado_en,
        "correlationId": traducido.correlation_id or cambio.id_registro,
        "usuarioId": traducido.usuario_id,
    }
    repetidos = envoltura.keys() & traducido.datos.keys()
    if repetidos:
        raise ValueError(f"El traductor repite campos de la envoltura: {sorted(repetidos)}.")
    return EventoDeDominio(
        fuente=traducido.fuente,
        nombre=traducido.nombre,
        detalle=envoltura | dict(traducido.datos),
    )
