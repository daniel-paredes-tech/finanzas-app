"""Caso de uso: los N meses que acaban en `hasta`, también los que no tienen datos (ADR 0017)."""

from __future__ import annotations

from compartido.mes import Mes
from contextos.informes.aplicacion.repositorio_resumenes import RepositorioDeResumenes
from contextos.informes.dominio.resumen_mensual import ResumenMensual

MESES_MAXIMOS = 24


class NumeroDeMesesInvalido(ValueError):
    """`meses` fuera de 1..24. La API lo comprueba antes; esto protege el caso de uso."""


class ObtenerEvolucion:
    def __init__(self, resumenes: RepositorioDeResumenes) -> None:
        self._resumenes = resumenes

    def ejecutar(self, usuario_id: str, hasta: Mes, meses: int) -> list[ResumenMensual]:
        if type(meses) is not int or not 1 <= meses <= MESES_MAXIMOS:
            raise NumeroDeMesesInvalido()
        desde = hasta.desplazar(-(meses - 1))
        guardados = {
            g.resumen.mes: g.resumen for g in self._resumenes.listar(usuario_id, desde, hasta)
        }
        return [
            guardados.get(mes, ResumenMensual(mes))
            for mes in (desde.desplazar(n) for n in range(meses))
        ]
