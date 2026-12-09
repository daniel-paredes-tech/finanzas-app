"""Caso de uso: pasar a `CONFIRMADO` el ticket de una transacción registrada (ADR 0024).

Lo dispara `TransaccionRegistrada` con `origen = TICKET`: el `origenId` es el id del ticket.
Naturalmente idempotente: si el ticket ya está confirmado (un evento repetido) o ya no existe
(se eliminó), no hace nada. Si el procesador escribe a la vez (versión distinta), se vuelve a
leer y se reintenta: la transacción ya existe, así que el ticket debe acabar confirmado.
"""

from contextos.tickets.aplicacion.reloj import Reloj
from contextos.tickets.aplicacion.repositorio import RepositorioDeTickets
from contextos.tickets.dominio.errores import TicketNoEncontrado, VersionDistinta

INTENTOS = 3


class MarcarConfirmado:
    def __init__(self, tickets: RepositorioDeTickets, reloj: Reloj) -> None:
        self._tickets = tickets
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_ticket: str) -> bool:
        """True si lo ha confirmado ahora; False si no había nada que hacer."""
        for _ in range(INTENTOS):
            ticket = self._tickets.obtener(usuario_id, id_ticket)
            if ticket is None or not ticket.estado.abierto:
                return False
            try:
                self._tickets.guardar(usuario_id, ticket.confirmar(self._reloj()), ticket.version)
            except TicketNoEncontrado:
                return False
            except VersionDistinta:
                continue
            return True
        # Tres carreras seguidas no deberían ocurrir: se propaga y el evento se reintenta.
        raise VersionDistinta()
