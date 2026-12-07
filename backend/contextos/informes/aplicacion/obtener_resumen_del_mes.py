"""Caso de uso: el resumen de un mes para la API (ADR 0017)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from compartido.mes import Mes
from contextos.informes.aplicacion.repositorio_resumenes import RepositorioDeResumenes
from contextos.informes.dominio.resumen_mensual import ResumenMensual


@dataclass(frozen=True, slots=True)
class VistaDelResumen:
    """`recalculado_en` es `None` si el mes aún no tiene resumen: entonces todo es cero."""

    resumen: ResumenMensual
    recalculado_en: datetime | None


class ObtenerResumenDelMes:
    def __init__(self, resumenes: RepositorioDeResumenes) -> None:
        self._resumenes = resumenes

    def ejecutar(self, usuario_id: str, mes: Mes) -> VistaDelResumen:
        guardado = self._resumenes.obtener(usuario_id, mes)
        if guardado is None:
            return VistaDelResumen(ResumenMensual(mes), None)
        return VistaDelResumen(guardado.resumen, guardado.recalculado_en)
