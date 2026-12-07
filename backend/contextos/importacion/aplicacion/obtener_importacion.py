"""Caso de uso: el estado y el informe de una importación de la persona (ADR 0020)."""

from __future__ import annotations

from contextos.importacion.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.importacion.dominio.errores import ImportacionNoEncontrada
from contextos.importacion.dominio.importacion import Importacion


class ObtenerImportacion:
    def __init__(self, importaciones: RepositorioDeImportaciones) -> None:
        self._importaciones = importaciones

    def ejecutar(self, usuario_id: str, id_importacion: str) -> Importacion:
        importacion = self._importaciones.obtener(usuario_id, id_importacion)
        if importacion is None:
            raise ImportacionNoEncontrada()
        return importacion
