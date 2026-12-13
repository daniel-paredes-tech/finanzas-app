"""Adaptador S3 del almacén de las fotos de tickets (ADR 0024).

- **Presigned POST**, y no PUT: su política fija la clave exacta, el tamaño máximo
  (`content-length-range`) y el tipo (`Content-Type: image/jpeg`), y S3 rechaza lo que no
  cumpla. La firma la hace el rol de la Lambda de la API, que solo puede `PutObject` en el
  bucket; la clave la fija la política, así que nadie sube a la carpeta de otro.
- Leer: como mucho `tamano_maximo + 1` bytes, por si el objeto miente sobre su tamaño.
- La URL vale 5 minutos, como la de las importaciones.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

from contextos.tickets.aplicacion.almacen_de_fotos import FotoDemasiadoGrande, UrlDeSubida

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client

SEGUNDOS_DE_VALIDEZ = 300
TIPO = "image/jpeg"
_NO_EXISTE = ("NoSuchKey", "404")


class AlmacenS3:
    def __init__(self, cliente: S3Client, bucket: str) -> None:
        self._cliente = cliente
        self._bucket = bucket

    def url_de_subida(self, clave: str, tamano_maximo: int, ahora: datetime) -> UrlDeSubida:
        post = self._cliente.generate_presigned_post(
            Bucket=self._bucket,
            Key=clave,
            Fields={"Content-Type": TIPO},
            Conditions=[["content-length-range", 1, tamano_maximo], {"Content-Type": TIPO}],
            ExpiresIn=SEGUNDOS_DE_VALIDEZ,
        )
        return UrlDeSubida(
            url=str(post["url"]),
            campos={str(k): str(v) for k, v in post["fields"].items()},
            caduca_en=ahora + timedelta(seconds=SEGUNDOS_DE_VALIDEZ),
        )

    def leer(self, clave: str, tamano_maximo: int) -> bytes | None:
        try:
            respuesta = self._cliente.get_object(Bucket=self._bucket, Key=clave)
        except ClientError as error:
            if str(error.response.get("Error", {}).get("Code", "")) in _NO_EXISTE:
                return None
            raise
        if respuesta.get("ContentLength", 0) > tamano_maximo:
            raise FotoDemasiadoGrande()
        datos = respuesta["Body"].read(tamano_maximo + 1)
        if len(datos) > tamano_maximo:
            raise FotoDemasiadoGrande()
        return datos

    def borrar(self, clave: str) -> None:
        self._cliente.delete_object(Bucket=self._bucket, Key=clave)
