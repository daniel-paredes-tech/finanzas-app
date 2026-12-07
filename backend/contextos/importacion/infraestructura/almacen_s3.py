"""Adaptador S3 del almacén de los CSV (ADR 0020).

- **Presigned POST**, y no PUT: su política fija la clave exacta y el tamaño máximo
  (`content-length-range`), y S3 rechaza lo que no cumpla. Una presigned PUT no puede limitar
  el tamaño. La firma la hace el rol de la Lambda de la API, que solo puede `PutObject` en el
  bucket; la clave la fija la política, así que nadie sube a la carpeta de otro.
- Leer: con `IfMatch` del etag del evento, para leer **esa** versión y no otra subida posterior
  (S3 responde 412 si el objeto ya es otro, revisión S-B1); y como mucho `tamano_maximo + 1`
  bytes (por si el objeto miente sobre su tamaño).
- La URL vale 5 minutos: de sobra para elegir el archivo, y la ventana para volver a subir con
  la misma URL es corta.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

from contextos.importacion.aplicacion.almacen_de_archivos import (
    ArchivoCambiado,
    ArchivoDemasiadoGrande,
    UrlDeSubida,
)

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client

SEGUNDOS_DE_VALIDEZ = 300  # 5 minutos para empezar la subida
_NO_EXISTE = ("NoSuchKey", "404")
_OTRA_VERSION = ("PreconditionFailed", "412")


class AlmacenS3:
    def __init__(self, cliente: S3Client, bucket: str) -> None:
        self._cliente = cliente
        self._bucket = bucket

    def url_de_subida(self, clave: str, tamano_maximo: int, ahora: datetime) -> UrlDeSubida:
        post = self._cliente.generate_presigned_post(
            Bucket=self._bucket,
            Key=clave,
            Conditions=[["content-length-range", 1, tamano_maximo]],
            ExpiresIn=SEGUNDOS_DE_VALIDEZ,
        )
        return UrlDeSubida(
            url=str(post["url"]),
            campos={str(k): str(v) for k, v in post["fields"].items()},
            caduca_en=ahora + timedelta(seconds=SEGUNDOS_DE_VALIDEZ),
        )

    def leer(self, clave: str, tamano_maximo: int, etag: str) -> bytes | None:
        try:
            respuesta = self._cliente.get_object(
                Bucket=self._bucket, Key=clave, IfMatch=_entre_comillas(etag)
            )
        except ClientError as error:
            codigo = str(error.response.get("Error", {}).get("Code", ""))
            if codigo in _NO_EXISTE:
                return None
            if codigo in _OTRA_VERSION:
                raise ArchivoCambiado() from None
            raise
        if respuesta.get("ContentLength", 0) > tamano_maximo:
            raise ArchivoDemasiadoGrande()
        datos = respuesta["Body"].read(tamano_maximo + 1)
        if len(datos) > tamano_maximo:
            raise ArchivoDemasiadoGrande()
        return datos

    def borrar(self, clave: str) -> None:
        self._cliente.delete_object(Bucket=self._bucket, Key=clave)


def _entre_comillas(etag: str) -> str:
    """El evento de S3 trae el etag sin comillas; la cabecera If-Match las lleva."""
    return etag if etag.startswith('"') else f'"{etag}"'
