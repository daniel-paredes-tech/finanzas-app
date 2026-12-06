"""Caso de uso: recalcular el resumen de un mes desde sus copias (ADR 0017, decisión 2).

Recalcular es idempotente: dos veces dan lo mismo. Con el bloqueo optimista, dos recálculos
simultáneos no pueden dejar guardado el del que leyó antes; con la comparación final, un
recálculo que no cambia nada no escribe (y no emite un `ResumenMensualRecalculado` repetido).
"""

from __future__ import annotations

from compartido.mes import Mes
from contextos.informes.aplicacion.reloj import Reloj
from contextos.informes.aplicacion.repositorio_copias import RepositorioDeCopias
from contextos.informes.aplicacion.repositorio_resumenes import (
    RepositorioDeResumenes,
    ResumenCambiado,
    ResumenGuardado,
)
from contextos.informes.dominio.resumen_mensual import ResumenMensual

INTENTOS = 3


class DemasiadosConflictos(Exception):
    """El resumen cambió en todos los intentos. EventBridge reintentará el evento."""


class RecalcularResumenDelMes:
    def __init__(
        self,
        resumenes: RepositorioDeResumenes,
        copias: RepositorioDeCopias,
        reloj: Reloj,
        intentos: int = INTENTOS,
    ) -> None:
        self._resumenes = resumenes
        self._copias = copias
        self._reloj = reloj
        self._intentos = intentos

    def ejecutar(self, usuario_id: str, mes: Mes) -> bool:
        """Devuelve si se escribió un resumen nuevo (False si ya estaba al día)."""
        for _ in range(self._intentos):
            # Primero el resumen y después las copias: si otro recálculo escribe entre medias,
            # habrá leído copias iguales o más nuevas y la versión ya no coincidirá.
            anterior = self._resumenes.obtener(usuario_id, mes)
            calculado = ResumenMensual.calcular(
                mes, self._copias.movimientos_del_mes(usuario_id, mes)
            )
            if anterior is not None and anterior.resumen == calculado:
                return False
            ahora = self._reloj()
            nuevo = ResumenGuardado(
                resumen=calculado,
                version=1 if anterior is None else anterior.version + 1,
                creado_en=ahora if anterior is None else anterior.creado_en,
                recalculado_en=ahora,
            )
            try:
                self._resumenes.guardar(
                    usuario_id, nuevo, None if anterior is None else anterior.version
                )
                return True
            except ResumenCambiado:
                continue
        raise DemasiadosConflictos()
