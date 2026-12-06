"""Repositorio falso de plantillas en memoria para los tests de los casos de uso.

Imita las reglas del puerto (escrituras condicionales y bloqueo optimista) sin AWS. El
adaptador de DynamoDB pasa los mismos tests de comportamiento en tests/integracion/, así que
este falso no puede desviarse sin que se note.
"""

from contextos.plantillas.dominio.errores import (
    PlantillaNoEncontrada,
    PlantillaYaExiste,
    VersionDistinta,
)
from contextos.plantillas.dominio.plantilla import Plantilla

Clave = tuple[str, str]  # (usuario_id, id)


class RepositorioEnMemoria:
    def __init__(self) -> None:
        self.items: dict[Clave, Plantilla] = {}
        self.escrituras = 0

    def crear(self, usuario_id: str, plantilla: Plantilla) -> None:
        clave = (usuario_id, plantilla.id)
        if clave in self.items:
            if self.items[clave] == plantilla:
                return  # reintento de una escritura ya aplicada, como el adaptador real
            raise PlantillaYaExiste()
        self.items[clave] = plantilla
        self.escrituras += 1

    def obtener(self, usuario_id: str, id_: str) -> Plantilla | None:
        return self.items.get((usuario_id, id_))

    def guardar_edicion(self, usuario_id: str, plantilla: Plantilla, version_esperada: int) -> None:
        clave = (usuario_id, plantilla.id)
        if self.items.get(clave) == plantilla:
            return  # reintento de una edición ya aplicada, como el adaptador real
        self._comprobar_version(clave, version_esperada)
        self.items[clave] = plantilla
        self.escrituras += 1

    def eliminar(self, usuario_id: str, id_: str, version_esperada: int) -> None:
        clave = (usuario_id, id_)
        self._comprobar_version(clave, version_esperada)
        del self.items[clave]
        self.escrituras += 1

    def listar(self, usuario_id: str, *, limite: int) -> list[Plantilla]:
        # Como un Query por prefijo de SK: orden por id, y para al llegar al límite.
        return [p for (usuario, _), p in sorted(self.items.items()) if usuario == usuario_id][
            :limite
        ]

    def _comprobar_version(self, clave: Clave, version_esperada: int) -> None:
        actual = self.items.get(clave)
        if actual is None:
            raise PlantillaNoEncontrada()
        if actual.version != version_esperada:
            raise VersionDistinta()
