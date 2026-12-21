"""Caso de uso: la exportación que ve la persona y, si está lista, su enlace de descarga.

El estado visible aplica los plazos (dominio). Con LISTA, cada consulta firma una URL nueva de
15 minutos: un enlace caducado se renueva volviendo a consultar (plan 7.2).
"""

from __future__ import annotations

from contextos.portabilidad.aplicacion.almacen_de_portabilidad import (
    AlmacenDePortabilidad,
    UrlFirmada,
)
from contextos.portabilidad.aplicacion.reloj import Reloj
from contextos.portabilidad.aplicacion.repositorio_exportaciones import RepositorioDeExportaciones
from contextos.portabilidad.dominio.errores import ExportacionNoEncontrada
from contextos.portabilidad.dominio.exportacion import Estado, Exportacion


class ObtenerExportacion:
    def __init__(
        self,
        exportaciones: RepositorioDeExportaciones,
        almacen: AlmacenDePortabilidad,
        reloj: Reloj,
    ) -> None:
        self._exportaciones = exportaciones
        self._almacen = almacen
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_: str) -> tuple[Exportacion, UrlFirmada | None]:
        exportacion = self._exportaciones.obtener(usuario_id, id_)
        if exportacion is None:
            raise ExportacionNoEncontrada()
        ahora = self._reloj()
        visible = exportacion.visible_en(ahora)
        if visible.estado is not Estado.LISTA:
            return visible, None
        return visible, self._almacen.url_de_descarga(usuario_id, id_, ahora)
