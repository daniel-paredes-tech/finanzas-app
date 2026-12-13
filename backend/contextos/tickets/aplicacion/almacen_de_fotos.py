"""Puerto: dónde se suben, se leen y se borran las fotos (S3 en producción, ADR 0024)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
class UrlDeSubida:
    """Una subida directa del navegador: un formulario con estos campos y la foto."""

    url: str
    campos: dict[str, str]
    caduca_en: datetime


class FotoDemasiadoGrande(Exception):
    """La foto pasa del tamaño máximo (no debería: S3 lo impide al subirla)."""


class AlmacenDeFotos(Protocol):
    def url_de_subida(self, clave: str, tamano_maximo: int, ahora: datetime) -> UrlDeSubida:
        """Una subida que solo puede escribir una JPEG en `clave`, de como mucho
        `tamano_maximo` bytes."""
        ...

    def leer(self, clave: str, tamano_maximo: int) -> bytes | None:
        """La foto, o None si no existe. Lanza `FotoDemasiadoGrande` si se pasa del tamaño."""
        ...

    def borrar(self, clave: str) -> None:
        """La borra (no es un error que no exista)."""
        ...
