"""Caso de uso: la importación que ve la persona, con los plazos aplicados (dominio)."""

from __future__ import annotations

from contextos.portabilidad.aplicacion.reloj import Reloj
from contextos.portabilidad.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.portabilidad.dominio.errores import ImportacionNoEncontrada
from contextos.portabilidad.dominio.importacion_completa import ImportacionCompleta


class ObtenerImportacion:
    def __init__(self, importaciones: RepositorioDeImportaciones, reloj: Reloj) -> None:
        self._importaciones = importaciones
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_: str) -> ImportacionCompleta:
        importacion = self._importaciones.obtener(usuario_id, id_)
        if importacion is None:
            raise ImportacionNoEncontrada()
        return importacion.visible_en(self._reloj())
