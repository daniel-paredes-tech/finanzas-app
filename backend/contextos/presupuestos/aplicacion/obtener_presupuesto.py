"""Caso de uso: el presupuesto de una categoría, con su versión (para el `ETag`)."""

from contextos.presupuestos.aplicacion.repositorio import RepositorioDePresupuestos
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.errores import PresupuestoNoEncontrado
from contextos.presupuestos.dominio.presupuesto import Presupuesto


class ObtenerPresupuesto:
    def __init__(self, repositorio: RepositorioDePresupuestos) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str, categoria: CategoriaGasto) -> Presupuesto:
        presupuesto = self._repositorio.obtener(usuario_id, categoria)
        if presupuesto is None:
            raise PresupuestoNoEncontrado()
        return presupuesto
