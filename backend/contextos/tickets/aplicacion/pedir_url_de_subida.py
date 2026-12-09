"""Caso de uso: crear un ticket y dar la URL donde subir su foto (ADR 0024).

El ticket y su cupo diario se crean juntos (atómico): si el id ya existe no se gasta cupo, y si
no queda cupo no se crea el ticket. El día del cupo es el UTC, como el del ADR 0019.
"""

from __future__ import annotations

from compartido.cupo import VentanaDeCupo
from contextos.tickets.aplicacion.almacen_de_fotos import AlmacenDeFotos, UrlDeSubida
from contextos.tickets.aplicacion.clave_de_foto import clave_de_la_foto
from contextos.tickets.aplicacion.reloj import Reloj
from contextos.tickets.aplicacion.repositorio import RepositorioDeTickets
from contextos.tickets.dominio.errores import CupoDeFotosAgotado
from contextos.tickets.dominio.ticket import LIMITE_DIARIO, TAMANO_MAXIMO_BYTES, Ticket


class PedirUrlDeSubida:
    def __init__(
        self, tickets: RepositorioDeTickets, almacen: AlmacenDeFotos, reloj: Reloj
    ) -> None:
        self._tickets = tickets
        self._almacen = almacen
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_ticket: str) -> tuple[Ticket, UrlDeSubida]:
        ahora = self._reloj()
        ticket = Ticket.crear(id_ticket, ahora)
        ventana = VentanaDeCupo.de_instante(usuario_id, ahora)
        if not self._tickets.crear_con_cupo(usuario_id, ticket, ventana.dia, LIMITE_DIARIO):
            raise CupoDeFotosAgotado(ventana.segundos_hasta_el_cambio(ahora))
        url = self._almacen.url_de_subida(
            clave_de_la_foto(usuario_id, id_ticket), TAMANO_MAXIMO_BYTES, ahora
        )
        return ticket, url
