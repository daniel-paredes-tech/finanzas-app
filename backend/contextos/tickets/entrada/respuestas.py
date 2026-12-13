"""Del dominio de tickets al JSON del contrato (`UrlDeSubidaDeTicket`, `Ticket`,
`ListaDeTickets`)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from contextos.tickets.aplicacion.almacen_de_fotos import UrlDeSubida
from contextos.tickets.dominio.datos_extraidos import DatosExtraidos
from contextos.tickets.dominio.ticket import TAMANO_MAXIMO_BYTES, Ticket


def _instante(momento: datetime) -> str:
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def url_a_json(id_ticket: str, url: UrlDeSubida) -> dict[str, Any]:
    return {
        "id": id_ticket,
        "url": url.url,
        "campos": dict(url.campos),
        "caducaEn": _instante(url.caduca_en),
        "tamanoMaximoBytes": TAMANO_MAXIMO_BYTES,
    }


def ticket_a_json(ticket: Ticket, ahora: datetime) -> dict[str, Any]:
    """Con el estado **visible**: un ticket atascado en PROCESANDO se ve FALLIDO por plazo
    (mantenimiento 01, B2; la regla es del dominio)."""
    datos = ticket.datos_extraidos
    visible = ticket.estado_visible(ahora)
    return {
        "id": ticket.id,
        "estado": visible.estado.value,
        "motivo": None if visible.motivo is None else visible.motivo.value,
        "creadoEn": _instante(ticket.creado_en),
        "version": ticket.version,
        "datosExtraidos": None if datos is None else _datos_a_json(datos),
    }


def lista_a_json(tickets: list[Ticket], truncado: bool, ahora: datetime) -> dict[str, Any]:
    return {"tickets": [ticket_a_json(t, ahora) for t in tickets], "truncado": truncado}


def _datos_a_json(datos: DatosExtraidos) -> dict[str, Any]:
    campos: dict[str, Any] = {
        "fecha": None if datos.fecha is None else datos.fecha.isoformat(),
        "importeCentimos": datos.importe_centimos,
        "categoria": None if datos.categoria is None else datos.categoria.value,
        "metodoPago": None if datos.metodo_pago is None else datos.metodo_pago.value,
        "comercio": datos.comercio,
    }
    # El contrato no admite null en estos campos: lo que no se leyó, no aparece.
    return {k: v for k, v in campos.items() if v is not None}
