"""Caso de uso: la comparativa de un mes (ADR 0021, B7). Una sola lectura de resúmenes."""

from __future__ import annotations

from compartido.mes import Mes
from contextos.informes.aplicacion.repositorio_resumenes import RepositorioDeResumenes
from contextos.informes.dominio.comparativa import MESES_DE_LA_MEDIA, Comparativa, comparar


class ObtenerComparativa:
    def __init__(self, resumenes: RepositorioDeResumenes) -> None:
        self._resumenes = resumenes

    def ejecutar(self, usuario_id: str, mes: Mes) -> Comparativa:
        desde = mes.desplazar(-MESES_DE_LA_MEDIA)
        guardados = self._resumenes.listar(usuario_id, desde, mes)
        return comparar(mes, {g.resumen.mes: g.resumen for g in guardados})
