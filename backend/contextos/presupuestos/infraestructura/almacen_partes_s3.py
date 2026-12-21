"""Adaptador S3 de las partes de presupuestos en el bucket de portabilidad (mejora 05, ADR 0036).

Solo `<sub>/exportaciones/<id>/presupuestos.parte.json`, `<sub>/importaciones/<id>/presupuestos.
import.json` y `<sub>/importaciones/<id>/presupuestos.resultado.json` (FF-27). El rol no puede
listar el bucket, así que una parte que no existe da 403 en vez de 404: las dos son "no está",
pero el 403 avisa (`avisar_acceso_denegado`, solo con el código de S3: nunca la clave, que lleva
el `sub`), por si fuera un permiso que falta (plan 18.3).
El resultado se escribe con `If-None-Match: *`: el primero gana.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client

CONTEXTO = "presupuestos"
_NO_EXISTE = ("NoSuchKey", "404")
_DENEGADO = ("AccessDenied", "403")
_YA_EXISTE = ("PreconditionFailed", "412", "ConditionalRequestConflict", "409")


class AlmacenDePartesS3:
    def __init__(
        self,
        cliente: S3Client,
        bucket: str,
        avisar_acceso_denegado: Callable[[str], None] = lambda _codigo: None,
    ) -> None:
        self._cliente = cliente
        self._bucket = bucket
        self._avisar_acceso_denegado = avisar_acceso_denegado

    def escribir_parte_exportada(self, usuario_id: str, id_: str, contenido: bytes) -> None:
        clave = f"{usuario_id}/exportaciones/{id_}/{CONTEXTO}.parte.json"
        self._cliente.put_object(
            Bucket=self._bucket, Key=clave, Body=contenido, ContentType="application/json"
        )

    def leer_parte_importada(self, usuario_id: str, id_: str) -> bytes | None:
        clave = f"{usuario_id}/importaciones/{id_}/{CONTEXTO}.import.json"
        try:
            respuesta = self._cliente.get_object(Bucket=self._bucket, Key=clave)
        except ClientError as error:
            codigo = _codigo(error)
            if codigo in _DENEGADO:
                self._avisar_acceso_denegado(codigo)
                return None
            if codigo in _NO_EXISTE:
                return None
            raise
        return respuesta["Body"].read()

    def escribir_resultado(self, usuario_id: str, id_: str, contenido: bytes) -> bool:
        clave = f"{usuario_id}/importaciones/{id_}/{CONTEXTO}.resultado.json"
        try:
            self._cliente.put_object(
                Bucket=self._bucket,
                Key=clave,
                Body=contenido,
                ContentType="application/json",
                IfNoneMatch="*",
            )
        except ClientError as error:
            if _codigo(error) in _YA_EXISTE:
                return False
            raise
        return True


def _codigo(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))
