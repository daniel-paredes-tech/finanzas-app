"""Caso de uso: la proyección del mes de `hoy` (ADR 0021). `hoy` lo da el cliente (B2)."""

from __future__ import annotations

from datetime import date

from compartido.mes import Mes
from contextos.informes.aplicacion.recurrentes_pendientes import RecurrentesPendientes
from contextos.informes.aplicacion.repositorio_copias import RepositorioDeCopias
from contextos.informes.dominio.proyeccion import Proyeccion, calcular_proyeccion


class ObtenerProyeccion:
    def __init__(self, copias: RepositorioDeCopias, recurrentes: RecurrentesPendientes) -> None:
        self._copias = copias
        self._recurrentes = recurrentes

    def ejecutar(self, usuario_id: str, hoy: date) -> Proyeccion:
        mes = Mes.de_fecha(hoy)
        return calcular_proyeccion(
            hoy,
            self._copias.movimientos_del_mes(usuario_id, mes),
            recurrentes_pendientes=self._recurrentes.del_mes(usuario_id, mes),
        )
