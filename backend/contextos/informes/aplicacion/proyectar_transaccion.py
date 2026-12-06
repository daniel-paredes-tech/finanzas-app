"""Caso de uso: reflejar un evento de transacción en las copias y en el resumen (ADR 0017).

Siempre se recalcula, aunque la copia no haya cambiado (evento repetido o atrasado): si la
Lambda murió entre la copia y el recálculo, el reintento es lo único que lo arregla.
"""

from __future__ import annotations

from datetime import timedelta

from compartido.mes import Mes
from contextos.informes.aplicacion.cambio_de_transaccion import (
    CambioDeTransaccion,
    Eliminada,
    Modificada,
    Registrada,
)
from contextos.informes.aplicacion.recalcular_resumen_del_mes import RecalcularResumenDelMes
from contextos.informes.aplicacion.reloj import Reloj
from contextos.informes.aplicacion.repositorio_copias import RepositorioDeCopias

# Lo que vive una lápida (ADR 0017): más que cualquier reintento automático de AWS.
VIDA_DE_UNA_LAPIDA = timedelta(days=30)


class ProyectarTransaccion:
    def __init__(
        self, copias: RepositorioDeCopias, recalcular: RecalcularResumenDelMes, reloj: Reloj
    ) -> None:
        self._copias = copias
        self._recalcular = recalcular
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, cambio: CambioDeTransaccion) -> None:
        ahora = self._reloj()
        meses: set[Mes]
        match cambio:
            case Registrada(transaccion):
                self._copias.guardar(usuario_id, transaccion.movimiento, ahora)
                meses = {transaccion.movimiento.mes}
            case Modificada(antes, despues):
                self._copias.guardar(usuario_id, despues.movimiento, ahora)
                # Una edición no cambia la fecha (ADR 0002); por si acaso, los dos meses.
                meses = {antes.movimiento.mes, despues.movimiento.mes}
            case Eliminada(transaccion):
                self._copias.marcar_eliminado(
                    usuario_id, transaccion.movimiento, ahora, ahora + VIDA_DE_UNA_LAPIDA
                )
                meses = {transaccion.movimiento.mes}
        for mes in sorted(meses):
            self._recalcular.ejecutar(usuario_id, mes)
