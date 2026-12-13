"""Caso de uso: los tickets abiertos (por revisar, en proceso o fallidos), los más recientes
primero. Los confirmados no salen: ya son un movimiento."""

from contextos.tickets.aplicacion.repositorio import RepositorioDeTickets
from contextos.tickets.dominio.ticket import DIAS_DE_VIDA, LIMITE_DIARIO, Ticket

TOPE_DE_LA_LISTA = 100  # el de `ListaDeTickets` en el contrato
# Lectura acotada: con 10 fotos al día y 30 días de vida no puede haber muchos más (el TTL de
# DynamoDB borra con hasta 48 h de retraso, de ahí el margen).
TOPE_DE_LECTURA = LIMITE_DIARIO * (DIAS_DE_VIDA + 3)


class ListarTickets:
    def __init__(self, tickets: RepositorioDeTickets) -> None:
        self._tickets = tickets

    def ejecutar(self, usuario_id: str) -> tuple[list[Ticket], bool]:
        """(tickets, truncado). `truncado` si había más abiertos que el tope de la lista."""
        abiertos = [
            t for t in self._tickets.listar(usuario_id, limite=TOPE_DE_LECTURA) if t.estado.abierto
        ]
        abiertos.sort(key=lambda t: (t.creado_en, t.id), reverse=True)
        return abiertos[:TOPE_DE_LA_LISTA], len(abiertos) > TOPE_DE_LA_LISTA
