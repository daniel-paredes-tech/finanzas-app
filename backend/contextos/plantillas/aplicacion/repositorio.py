"""Puerto del repositorio de plantillas: lo que los casos de uso necesitan guardar y leer.

Es una interfaz (`Protocol`): el adaptador de DynamoDB vive en `infraestructura/` y los tests
usan uno en memoria. Cambiar de base de datos = escribir otro adaptador (CLAUDE.md 3.3).

Todas las operaciones reciben el `usuario_id`: una plantilla de otra persona es, a todos los
efectos, una que no existe.
"""

from typing import Protocol

from contextos.plantillas.dominio.plantilla import Plantilla


class RepositorioDePlantillas(Protocol):
    def crear(self, usuario_id: str, plantilla: Plantilla) -> None:
        """Guarda una plantilla nueva.

        Lanza `PlantillaYaExiste` si ya hay una con ese id: crear dos veces no duplica
        (CLAUDE.md 3.5). Si la que hay es **exactamente** esta (un reintento de una escritura
        que ya se aplicó), no es un error.
        """
        ...

    def obtener(self, usuario_id: str, id_: str) -> Plantilla | None:
        """La plantilla con ese id, o None si no existe."""
        ...

    def guardar_edicion(self, usuario_id: str, plantilla: Plantilla, version_esperada: int) -> None:
        """Sustituye la plantilla guardada, solo si sigue en `version_esperada`.

        Lanza `PlantillaNoEncontrada` o `VersionDistinta` (también si otra escritura está en
        curso sobre el mismo ítem). Si lo guardado ya es **exactamente** `plantilla` (un
        reintento de una edición ya aplicada), no es un error.
        """
        ...

    def eliminar(self, usuario_id: str, id_: str, version_esperada: int) -> None:
        """Elimina la plantilla si sigue en `version_esperada`.

        Lanza `PlantillaNoEncontrada` o `VersionDistinta`.
        """
        ...

    def listar(self, usuario_id: str, *, limite: int) -> list[Plantilla]:
        """Como mucho `limite` plantillas del usuario, en cualquier orden."""
        ...
