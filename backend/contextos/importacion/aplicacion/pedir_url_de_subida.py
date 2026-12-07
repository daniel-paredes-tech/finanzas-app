"""Caso de uso: empezar una importación y dar la URL donde subir el CSV (ADR 0020, E3).

La importación y su cupo diario se crean juntos (atómico): si el id ya existe no se gasta
cupo, y si no queda cupo no se crea la importación. El día del cupo es el UTC.
"""

from __future__ import annotations

from datetime import UTC

from contextos.importacion.aplicacion.almacen_de_archivos import AlmacenDeArchivos, UrlDeSubida
from contextos.importacion.aplicacion.clave_de_archivo import clave_del_archivo
from contextos.importacion.aplicacion.reloj import Reloj
from contextos.importacion.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.importacion.dominio.importacion import (
    LIMITE_DIARIO,
    TAMANO_MAXIMO_BYTES,
    Importacion,
)


class PedirUrlDeSubida:
    def __init__(
        self, importaciones: RepositorioDeImportaciones, almacen: AlmacenDeArchivos, reloj: Reloj
    ) -> None:
        self._importaciones = importaciones
        self._almacen = almacen
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_importacion: str) -> tuple[Importacion, UrlDeSubida]:
        ahora = self._reloj()
        importacion = Importacion.nueva(id_importacion, ahora)
        self._importaciones.crear_con_cupo(
            usuario_id, importacion, ahora.astimezone(UTC).date(), LIMITE_DIARIO
        )
        url = self._almacen.url_de_subida(
            clave_del_archivo(usuario_id, id_importacion), TAMANO_MAXIMO_BYTES, ahora
        )
        return importacion, url
