"""Adaptador S3 de la parte de transacciones de una exportación (mejora 05, ADR 0036).

Solo escribe `<sub>/exportaciones/<id>/transacciones.parte.json`: la política IAM del rol no le
deja más (FF-27). Las transacciones importadas no pasan por aquí: llegan con
`TransaccionSolicitada` (ADR 0005).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client

CONTEXTO = "transacciones"


class AlmacenDePartesS3:
    def __init__(self, cliente: S3Client, bucket: str) -> None:
        self._cliente = cliente
        self._bucket = bucket

    def escribir_parte_exportada(self, usuario_id: str, id_: str, contenido: bytes) -> None:
        clave = f"{usuario_id}/exportaciones/{id_}/{CONTEXTO}.parte.json"
        self._cliente.put_object(
            Bucket=self._bucket, Key=clave, Body=contenido, ContentType="application/json"
        )
