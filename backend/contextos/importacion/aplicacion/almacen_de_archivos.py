"""Puerto: dónde se suben y se leen los CSV (S3 en producción, ADR 0020)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
class UrlDeSubida:
    """Una subida directa del navegador: un formulario con estos campos y el archivo."""

    url: str
    campos: dict[str, str]
    caduca_en: datetime


class ArchivoDemasiadoGrande(Exception):
    """El archivo pasa del tamaño máximo (no debería: S3 lo impide al subirlo)."""


class ArchivoCambiado(Exception):
    """El archivo ya no es la versión que se pidió leer: alguien lo ha vuelto a subir."""


class AlmacenDeArchivos(Protocol):
    def url_de_subida(self, clave: str, tamano_maximo: int, ahora: datetime) -> UrlDeSubida:
        """Una subida que solo puede escribir en `clave` y de como mucho `tamano_maximo` bytes."""
        ...

    def leer(self, clave: str, tamano_maximo: int, etag: str) -> bytes | None:
        """El contenido de **esa versión** del archivo (`etag`), o None si no existe.

        Lanza `ArchivoCambiado` si el archivo es otro (se subió otra vez con la misma URL) y
        `ArchivoDemasiadoGrande` si se pasa del tamaño.
        """
        ...

    def borrar(self, clave: str) -> None:
        """Lo borra (no es un error que no exista)."""
        ...
