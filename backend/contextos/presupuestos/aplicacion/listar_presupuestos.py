"""Caso de uso: los presupuestos del usuario, por categoría."""

from contextos.presupuestos.aplicacion.repositorio import RepositorioDePresupuestos
from contextos.presupuestos.dominio.presupuesto import Presupuesto


class ListarPresupuestos:
    def __init__(self, repositorio: RepositorioDePresupuestos) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str) -> list[Presupuesto]:
        return self._repositorio.listar(usuario_id)
