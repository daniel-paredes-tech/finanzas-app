"""Caso de uso: un ticket por su id (el cliente lo consulta mientras se procesa)."""

from contextos.tickets.aplicacion.repositorio import RepositorioDeTickets
from contextos.tickets.dominio.errores import TicketNoEncontrado
from contextos.tickets.dominio.ticket import Ticket


class ObtenerTicket:
    def __init__(self, tickets: RepositorioDeTickets) -> None:
        self._tickets = tickets

    def ejecutar(self, usuario_id: str, id_ticket: str) -> Ticket:
        ticket = self._tickets.obtener(usuario_id, id_ticket)
        if ticket is None:
            raise TicketNoEncontrado()
        return ticket
