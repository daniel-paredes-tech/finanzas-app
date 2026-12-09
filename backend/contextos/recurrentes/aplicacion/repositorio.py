"""Puerto del repositorio de recurrentes: lo que los casos de uso necesitan guardar y leer.

Es una interfaz (`Protocol`): el adaptador de DynamoDB vive en `infraestructura/` y los tests
usan uno en memoria. Cambiar de base de datos = escribir otro adaptador (CLAUDE.md 3.3).

Todas las operaciones reciben el `usuario_id`: un recurrente de otra persona es, a todos los
efectos, uno que no existe.
"""

from typing import Protocol

from contextos.recurrentes.dominio.recurrente import Recurrente


class RepositorioDeRecurrentes(Protocol):
    def crear(self, usuario_id: str, recurrente: Recurrente) -> None:
        """Guarda un recurrente nuevo.

        Lanza `RecurrenteYaExiste` si ya hay uno con ese id: crear dos veces no duplica
        (CLAUDE.md 3.5). Si el que hay es **exactamente** este (un reintento de una escritura
        que ya se aplicó), no es un error.
        """
        ...

    def obtener(self, usuario_id: str, id_: str) -> Recurrente | None:
        """El recurrente con ese id, o None si no existe."""
        ...

    def guardar_edicion(
        self, usuario_id: str, recurrente: Recurrente, version_esperada: int
    ) -> None:
        """Sustituye el recurrente guardado, solo si sigue en `version_esperada`.

        Lanza `RecurrenteNoEncontrado` o `VersionDistinta` (también si otra escritura está en
        curso sobre el mismo ítem). Si lo guardado ya es **exactamente** `recurrente` (un
        reintento de una edición ya aplicada), no es un error.
        """
        ...

    def eliminar(self, usuario_id: str, id_: str, version_esperada: int) -> None:
        """Elimina el recurrente si sigue en `version_esperada`.

        Lanza `RecurrenteNoEncontrado` o `VersionDistinta`.
        """
        ...

    def listar(self, usuario_id: str, *, limite: int) -> list[Recurrente]:
        """Como mucho `limite` recurrentes del usuario, en cualquier orden."""
        ...
