"""Adaptador S3 del bucket de portabilidad (plan 3.3 y 9.2).

- Subida: **presigned POST**, que fija la clave exacta, el tipo (`application/zip`) y el tamaño
  máximo (`content-length-range`); S3 rechaza lo que no cumpla. La URL vale 5 minutos.
- Descarga: URL GET prefirmada de 15 minutos con `Content-Disposition: attachment`, para que el
  navegador guarde el archivo con su nombre. Cada consulta firma una nueva.
- Leer la subida: con `IfMatch` del ETag del evento (esa versión y no otra, ADR 0020, S-B1) y como
  mucho `tamano_maximo + 1` bytes.
- Las partes de una exportación se listan con su prefijo (S3 es fuertemente consistente).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

from contextos.portabilidad.aplicacion import claves
from contextos.portabilidad.aplicacion.almacen_de_portabilidad import (
    ArchivoCambiado,
    ArchivoDemasiadoGrande,
    UrlFirmada,
)
from contextos.portabilidad.dominio.partes import PARTES

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client

SEGUNDOS_DE_SUBIDA = 300
SEGUNDOS_DE_DESCARGA = 900
TIPO_ZIP = "application/zip"
TIPO_JSON = "application/json"
_NO_EXISTE = ("NoSuchKey", "404")
_OTRA_VERSION = ("PreconditionFailed", "412")
_SUFIJO_PARTE = ".parte.json"


class AlmacenS3:
    def __init__(self, cliente: S3Client, bucket: str) -> None:
        self._cliente = cliente
        self._bucket = bucket

    # --- Exportar ---

    def partes_presentes(self, usuario_id: str, id_: str) -> frozenset[str]:
        prefijo = claves.exportacion(usuario_id, id_)
        respuesta = self._cliente.list_objects_v2(Bucket=self._bucket, Prefix=prefijo)
        nombres = [str(o["Key"]).removeprefix(prefijo) for o in respuesta.get("Contents", [])]
        partes = [n.removesuffix(_SUFIJO_PARTE) for n in nombres if n.endswith(_SUFIJO_PARTE)]
        return frozenset(partes)

    def leer_parte_exportada(self, usuario_id: str, id_: str, contexto: str) -> bytes | None:
        return self._leer(claves.parte_exportada(usuario_id, id_, contexto))

    def escribir_zip(self, usuario_id: str, id_: str, contenido: bytes) -> None:
        self._escribir(claves.zip_exportado(usuario_id, id_), contenido, TIPO_ZIP)

    def borrar_partes_exportadas(self, usuario_id: str, id_: str) -> None:
        for contexto in PARTES:
            self._borrar(claves.parte_exportada(usuario_id, id_, contexto))

    def url_de_descarga(self, usuario_id: str, id_: str, ahora: datetime) -> UrlFirmada:
        url = self._cliente.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self._bucket,
                "Key": claves.zip_exportado(usuario_id, id_),
                "ResponseContentDisposition": f'attachment; filename="{claves.NOMBRE_ZIP}"',
                "ResponseContentType": TIPO_ZIP,
            },
            ExpiresIn=SEGUNDOS_DE_DESCARGA,
        )
        return UrlFirmada(url=url, caduca_en=ahora + timedelta(seconds=SEGUNDOS_DE_DESCARGA))

    # --- Importar ---

    def url_de_subida(
        self, usuario_id: str, id_: str, tamano_maximo: int, ahora: datetime
    ) -> UrlFirmada:
        post = self._cliente.generate_presigned_post(
            Bucket=self._bucket,
            Key=claves.subida(usuario_id, id_),
            Fields={"Content-Type": TIPO_ZIP},
            Conditions=[{"Content-Type": TIPO_ZIP}, ["content-length-range", 1, tamano_maximo]],
            ExpiresIn=SEGUNDOS_DE_SUBIDA,
        )
        return UrlFirmada(
            url=str(post["url"]),
            caduca_en=ahora + timedelta(seconds=SEGUNDOS_DE_SUBIDA),
            campos={str(k): str(v) for k, v in post["fields"].items()},
        )

    def leer_subida(self, usuario_id: str, id_: str, etag: str, tamano_maximo: int) -> bytes | None:
        try:
            respuesta = self._cliente.get_object(
                Bucket=self._bucket, Key=claves.subida(usuario_id, id_), IfMatch=_comillas(etag)
            )
        except ClientError as error:
            codigo = _codigo(error)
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

    def borrar_subida(self, usuario_id: str, id_: str) -> None:
        self._borrar(claves.subida(usuario_id, id_))

    def escribir_parte_importada(
        self, usuario_id: str, id_: str, contexto: str, contenido: bytes
    ) -> None:
        self._escribir(claves.parte_importada(usuario_id, id_, contexto), contenido, TIPO_JSON)

    def leer_parte_importada(self, usuario_id: str, id_: str, contexto: str) -> bytes | None:
        return self._leer(claves.parte_importada(usuario_id, id_, contexto))

    def leer_resultado(self, usuario_id: str, id_: str, contexto: str) -> bytes | None:
        return self._leer(claves.resultado(usuario_id, id_, contexto))

    def borrar_partes_importadas(self, usuario_id: str, id_: str) -> None:
        for contexto in PARTES:
            self._borrar(claves.parte_importada(usuario_id, id_, contexto))

    # --- Piezas ---

    def _leer(self, clave: str) -> bytes | None:
        try:
            respuesta = self._cliente.get_object(Bucket=self._bucket, Key=clave)
        except ClientError as error:
            if _codigo(error) in _NO_EXISTE:
                return None
            raise
        return respuesta["Body"].read()

    def _escribir(self, clave: str, contenido: bytes, tipo: str) -> None:
        self._cliente.put_object(Bucket=self._bucket, Key=clave, Body=contenido, ContentType=tipo)

    def _borrar(self, clave: str) -> None:
        self._cliente.delete_object(Bucket=self._bucket, Key=clave)


def _codigo(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))


def _comillas(etag: str) -> str:
    """El evento de S3 trae el ETag sin comillas; la cabecera If-Match las lleva."""
    return etag if etag.startswith('"') else f'"{etag}"'
