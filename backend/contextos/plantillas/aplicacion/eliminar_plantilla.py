"""Caso de uso: eliminar una plantilla con bloqueo optimista (CLAUDE.md 3.4).

No lee antes: el repositorio distingue "no existe" de "versión distinta" con la propia
escritura condicional. Las transacciones registradas con ella no cambian (su `origenId`
queda como dato histórico).
"""

from contextos.plantillas.aplicacion.repositorio import RepositorioDePlantillas


class EliminarPlantilla:
    def __init__(self, repositorio: RepositorioDePlantillas) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str, id_: str, version_esperada: int) -> None:
        self._repositorio.eliminar(usuario_id, id_, version_esperada)
