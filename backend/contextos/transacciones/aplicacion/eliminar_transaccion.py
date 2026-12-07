"""Caso de uso: eliminar una transacción con bloqueo optimista (CLAUDE.md 3.4).

No lee antes: el repositorio distingue "no existe" de "versión distinta" con la propia
escritura condicional.
"""

from datetime import date

from contextos.transacciones.aplicacion.repositorio import RepositorioDeTransacciones
from contextos.transacciones.dominio.id_determinista import es_id_determinista


class EliminarTransaccion:
    def __init__(self, repositorio: RepositorioDeTransacciones) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str, fecha: date, id_: str, version_esperada: int) -> None:
        # Un ID determinista se podría volver a pedir: se deja la marca para no recrearlo.
        self._repositorio.eliminar(
            usuario_id, fecha, id_, version_esperada, dejar_marca=es_id_determinista(id_)
        )
