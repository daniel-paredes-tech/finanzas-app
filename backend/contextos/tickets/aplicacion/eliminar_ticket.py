"""Caso de uso: descartar un ticket y borrar su foto, con bloqueo optimista (CLAUDE.md 3.4).

Primero el ticket (condicional a la versión) y después la foto. Si borrar la foto fallara, no
se pierde nada: el ciclo de vida del bucket la borra a los 30 días, y si llegara a procesarse,
una foto sin ticket se borra (`ProcesarFoto`). El movimiento registrado con el ticket, si lo
hay, no cambia: su `origenId` queda como dato histórico.
"""

from contextos.tickets.aplicacion.almacen_de_fotos import AlmacenDeFotos
from contextos.tickets.aplicacion.clave_de_foto import clave_de_la_foto
from contextos.tickets.aplicacion.repositorio import RepositorioDeTickets


class EliminarTicket:
    def __init__(self, tickets: RepositorioDeTickets, almacen: AlmacenDeFotos) -> None:
        self._tickets = tickets
        self._almacen = almacen

    def ejecutar(self, usuario_id: str, id_ticket: str, version_esperada: int) -> None:
        self._tickets.eliminar(usuario_id, id_ticket, version_esperada)
        self._almacen.borrar(clave_de_la_foto(usuario_id, id_ticket))
