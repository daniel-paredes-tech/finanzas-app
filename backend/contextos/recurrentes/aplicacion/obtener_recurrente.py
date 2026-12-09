"""Caso de uso: obtener un recurrente (con su versión, para el ETag)."""

from contextos.recurrentes.aplicacion.repositorio import RepositorioDeRecurrentes
from contextos.recurrentes.dominio.errores import RecurrenteNoEncontrado
from contextos.recurrentes.dominio.recurrente import Recurrente


class ObtenerRecurrente:
    def __init__(self, repositorio: RepositorioDeRecurrentes) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str, id_: str) -> Recurrente:
        recurrente = self._repositorio.obtener(usuario_id, id_)
        if recurrente is None:
            raise RecurrenteNoEncontrado()
        return recurrente
