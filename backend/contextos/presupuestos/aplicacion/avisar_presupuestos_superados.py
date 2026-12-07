"""Caso de uso: avisar de los presupuestos superados al recalcularse un resumen (ADR 0022).

Lo dispara `ResumenMensualRecalculado`, que puede llegar repetido o varias veces en el mismo
mes. Por cada presupuesto superado:

1. **Marca** el aviso (categoría y mes) con una escritura condicional. Si ya estaba, no hace
   nada más: un solo email por categoría y mes (CLAUDE.md 3.5).
2. **Envía** el aviso.
3. Si el envío falla, **quita la marca** y relanza el error (decisión D7): el reintento de
   Lambda volverá a intentarlo. Los avisos ya enviados conservan su marca y no se repiten.

Queda un hueco pequeño: si la Lambda muere entre marcar y enviar, ese aviso se pierde. Es
preferible a mandar dos (ADR 0022).
"""

from collections.abc import Mapping
from dataclasses import dataclass

from compartido.mes import Mes
from contextos.presupuestos.aplicacion.marcas_de_aviso import MarcasDeAviso
from contextos.presupuestos.aplicacion.notificador import Notificador
from contextos.presupuestos.aplicacion.reloj import MesActual
from contextos.presupuestos.aplicacion.repositorio import RepositorioDePresupuestos
from contextos.presupuestos.dominio.aviso import avisos_por_superar


@dataclass(frozen=True, slots=True)
class ResumenRecibido:
    """Lo que presupuestos necesita del resumen: el mes y lo gastado por categoría."""

    mes: Mes
    gastado_por_categoria: Mapping[str, int]


class AvisarPresupuestosSuperados:
    def __init__(
        self,
        repositorio: RepositorioDePresupuestos,
        marcas: MarcasDeAviso,
        notificador: Notificador,
        mes_actual: MesActual,
    ) -> None:
        self._repositorio = repositorio
        self._marcas = marcas
        self._notificador = notificador
        self._mes_actual = mes_actual

    def ejecutar(self, usuario_id: str, resumen: ResumenRecibido) -> int:
        """Devuelve cuántos avisos ha enviado en esta ejecución."""
        mes_actual = self._mes_actual()
        if resumen.mes < mes_actual:
            return 0  # D6: sin leer nada, un mes pasado nunca se avisa
        avisos = avisos_por_superar(
            self._repositorio.listar(usuario_id),
            resumen.gastado_por_categoria,
            resumen.mes,
            mes_actual,
        )
        enviados = 0
        for aviso in avisos:
            if not self._marcas.marcar(usuario_id, aviso.categoria, aviso.mes):
                continue
            try:
                self._notificador.enviar(usuario_id, aviso)
            except Exception:
                self._marcas.desmarcar(usuario_id, aviso.categoria, aviso.mes)
                raise
            enviados += 1
        return enviados
