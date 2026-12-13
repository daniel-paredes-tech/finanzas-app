"""Puerto del repositorio de tickets (`RECEIPT#`) y de su cupo diario (`RECEIPTQUOTA#`).

Es una interfaz (`Protocol`): el adaptador de DynamoDB vive en `infraestructura/` y los tests
usan uno en memoria. Todas las operaciones reciben el `usuario_id`: un ticket de otra persona
es, a todos los efectos, uno que no existe.
"""

from __future__ import annotations

from datetime import date
from typing import Protocol

from contextos.tickets.dominio.ticket import Ticket


class RepositorioDeTickets(Protocol):
    def crear_con_cupo(self, usuario_id: str, ticket: Ticket, dia: date, limite: int) -> bool:
        """Crea el ticket y gasta una foto del cupo del día, **juntos** (atómico).

        False (sin crearlo) si el cupo del día ya está en `limite`. Lanza `TicketYaExiste`
        (sin gastar cupo) si ya hay uno con ese id.
        """
        ...

    def obtener(self, usuario_id: str, id_: str) -> Ticket | None: ...

    def guardar(self, usuario_id: str, ticket: Ticket, version_esperada: int) -> None:
        """Sustituye el ticket guardado, solo si sigue en `version_esperada`.

        Lanza `TicketNoEncontrado` o `VersionDistinta`. Si lo guardado ya es **exactamente**
        `ticket` (un reintento de una escritura ya aplicada), no es un error.
        """
        ...

    def eliminar(self, usuario_id: str, id_: str, version_esperada: int) -> None:
        """Elimina el ticket si sigue en `version_esperada`.

        Lanza `TicketNoEncontrado` o `VersionDistinta`.
        """
        ...

    def listar(self, usuario_id: str, *, limite: int) -> list[Ticket]:
        """Como mucho `limite` tickets del usuario, de cualquier estado y en cualquier orden."""
        ...
