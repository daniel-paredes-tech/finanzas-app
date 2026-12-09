"""Caso de uso: crear el presupuesto de una categoría (`PUT` con `If-None-Match: *`)."""

from contextos.presupuestos.aplicacion.reloj import Reloj
from contextos.presupuestos.aplicacion.repositorio import RepositorioDePresupuestos
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.presupuesto import Presupuesto


class CrearPresupuesto:
    def __init__(self, repositorio: RepositorioDePresupuestos, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(
        self, usuario_id: str, categoria: CategoriaGasto, limite_centimos: int
    ) -> Presupuesto:
        """Si ya hay uno de esa categoría, `PresupuestoYaExiste`: no se pisa."""
        presupuesto = Presupuesto.crear(categoria, limite_centimos, self._reloj())
        self._repositorio.crear(usuario_id, presupuesto)
        return presupuesto
