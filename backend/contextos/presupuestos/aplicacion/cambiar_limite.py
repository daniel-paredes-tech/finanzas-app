"""Caso de uso: cambiar el límite con bloqueo optimista (CLAUDE.md 3.4).

Lee el actual para conservar su `creado_en`. Si la versión ya no es la esperada, falla sin
escribir; aun así la escritura es condicional, por si otro dispositivo guarda entre medias.
"""

from contextos.presupuestos.aplicacion.reloj import Reloj
from contextos.presupuestos.aplicacion.repositorio import RepositorioDePresupuestos
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.errores import PresupuestoNoEncontrado, VersionDistinta
from contextos.presupuestos.dominio.presupuesto import Presupuesto


class CambiarLimite:
    def __init__(self, repositorio: RepositorioDePresupuestos, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(
        self,
        usuario_id: str,
        categoria: CategoriaGasto,
        version_esperada: int,
        limite_centimos: int,
    ) -> Presupuesto:
        actual = self._repositorio.obtener(usuario_id, categoria)
        if actual is None:
            raise PresupuestoNoEncontrado()
        if actual.version != version_esperada:
            raise VersionDistinta()
        cambiado = actual.cambiar_limite(limite_centimos, self._reloj())
        self._repositorio.guardar_edicion(usuario_id, cambiado, version_esperada)
        return cambiado
