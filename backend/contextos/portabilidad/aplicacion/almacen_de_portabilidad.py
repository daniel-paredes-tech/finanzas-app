"""Puerto: el bucket de portabilidad (S3 en producción, plan 3.3).

Las claves las construye el adaptador a partir del usuario, el id y el contexto: los casos de
uso nunca manejan claves de S3 (llevan el `sub`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
class UrlFirmada:
    """Una URL prefirmada. Con `campos`, una presigned POST (subida desde el navegador)."""

    url: str
    caduca_en: datetime
    campos: dict[str, str] | None = field(default=None)


class ArchivoDemasiadoGrande(Exception):
    """La subida pasa del tamaño máximo (no debería: S3 lo impide al subirla)."""


class ArchivoCambiado(Exception):
    """La subida ya no es la versión que se pidió leer: alguien la ha vuelto a subir."""


class AlmacenDePortabilidad(Protocol):
    # --- Exportar ---
    def partes_presentes(self, usuario_id: str, id_: str) -> frozenset[str]:
        """Los contextos cuya parte de la exportación ya está en el bucket."""
        ...

    def leer_parte_exportada(self, usuario_id: str, id_: str, contexto: str) -> bytes | None: ...

    def escribir_zip(self, usuario_id: str, id_: str, contenido: bytes) -> None: ...

    def borrar_partes_exportadas(self, usuario_id: str, id_: str) -> None: ...

    def url_de_descarga(self, usuario_id: str, id_: str, ahora: datetime) -> UrlFirmada:
        """Una URL GET de 15 minutos que descarga el ZIP con su nombre."""
        ...

    # --- Importar ---
    def url_de_subida(
        self, usuario_id: str, id_: str, tamano_maximo: int, ahora: datetime
    ) -> UrlFirmada:
        """Una presigned POST que solo puede escribir la subida de esta importación."""
        ...

    def leer_subida(self, usuario_id: str, id_: str, etag: str, tamano_maximo: int) -> bytes | None:
        """**Esa versión** de la subida, o None si no existe. `ArchivoCambiado` o
        `ArchivoDemasiadoGrande`."""
        ...

    def borrar_subida(self, usuario_id: str, id_: str) -> None: ...

    def escribir_parte_importada(
        self, usuario_id: str, id_: str, contexto: str, contenido: bytes
    ) -> None: ...

    def leer_parte_importada(self, usuario_id: str, id_: str, contexto: str) -> bytes | None: ...

    def leer_resultado(self, usuario_id: str, id_: str, contexto: str) -> bytes | None: ...

    def borrar_partes_importadas(self, usuario_id: str, id_: str) -> None: ...
