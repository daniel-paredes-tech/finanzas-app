"""Adaptador: los archivos de una persona en un bucket, bajo `<sub>/` (ADR 0027).

- `claves`: `ListObjectsV2` con el prefijo `<sub>/` (con la barra: `<sub>-x/` no entra),
  paginando.
- `borrar`: `DeleteObjects` en lotes de 1000 (el máximo). Los buckets del proyecto no tienen
  versionado, así que borrar es borrar de verdad.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client

TAMANO_DE_LOTE = 1000


class ArchivosSinBorrar(Exception):
    """S3 no pudo borrar algún objeto. Sin las claves (llevan el `sub`)."""


class ArchivosS3:
    def __init__(
        self, cliente: S3Client, bucket: str, nombre: str, tamano_de_pagina: int = 1000
    ) -> None:
        self._cliente = cliente
        self._bucket = bucket
        self.nombre = nombre
        self._tamano_de_pagina = tamano_de_pagina

    def claves(self, usuario_id: str) -> list[str]:
        parametros: dict[str, Any] = {
            "Bucket": self._bucket,
            "Prefix": f"{usuario_id}/",
            "MaxKeys": self._tamano_de_pagina,
        }
        claves: list[str] = []
        while True:
            pagina = self._cliente.list_objects_v2(**parametros)
            claves += [objeto["Key"] for objeto in pagina.get("Contents", [])]
            if not pagina.get("IsTruncated"):
                return claves
            parametros["ContinuationToken"] = pagina["NextContinuationToken"]

    def borrar(self, claves: Sequence[str]) -> None:
        for inicio in range(0, len(claves), TAMANO_DE_LOTE):
            lote = claves[inicio : inicio + TAMANO_DE_LOTE]
            respuesta = self._cliente.delete_objects(
                Bucket=self._bucket,
                Delete={"Objects": [{"Key": clave} for clave in lote], "Quiet": True},
            )
            if respuesta.get("Errors"):
                raise ArchivosSinBorrar(
                    f"{len(respuesta['Errors'])} objetos sin borrar en {self.nombre}."
                )
