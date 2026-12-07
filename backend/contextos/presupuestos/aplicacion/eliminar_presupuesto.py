"""Caso de uso: eliminar un presupuesto con bloqueo optimista.

Las marcas de aviso del mes se quedan: volver a crearlo en el mismo mes no repite el email.
"""

from contextos.presupuestos.aplicacion.repositorio import RepositorioDePresupuestos
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto


class EliminarPresupuesto:
    def __init__(self, repositorio: RepositorioDePresupuestos) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str, categoria: CategoriaGasto, version_esperada: int) -> None:
        self._repositorio.eliminar(usuario_id, categoria, version_esperada)
