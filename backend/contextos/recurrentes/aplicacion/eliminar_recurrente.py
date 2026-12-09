"""Caso de uso: eliminar un recurrente con bloqueo optimista (CLAUDE.md 3.4).

No lee antes: el repositorio distingue "no existe" de "versión distinta" con la propia
escritura condicional. Las transacciones registradas con ella no cambian (su `origenId`
queda como dato histórico).
"""

from contextos.recurrentes.aplicacion.repositorio import RepositorioDeRecurrentes


class EliminarRecurrente:
    def __init__(self, repositorio: RepositorioDeRecurrentes) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str, id_: str, version_esperada: int) -> None:
        self._repositorio.eliminar(usuario_id, id_, version_esperada)
