"""Adaptador S3 del almacén de los CSV (ADR 0020, E3 y E6), con moto."""

import base64
import json
from datetime import timedelta

import pytest
from mypy_boto3_s3.client import S3Client

from contextos.importacion.aplicacion.almacen_de_archivos import (
    ArchivoCambiado,
    ArchivoDemasiadoGrande,
)
from contextos.importacion.infraestructura.almacen_s3 import SEGUNDOS_DE_VALIDEZ, AlmacenS3
from tests.integracion.importacion.conftest import BUCKET
from tests.unit.importacion.falsos import AHORA

CLAVE = "usuario/3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f.csv"


def test_la_subida_solo_vale_para_esa_clave_y_ese_tamano(cliente_s3: S3Client) -> None:
    url = AlmacenS3(cliente_s3, BUCKET).url_de_subida(CLAVE, 1024, AHORA)

    assert url.url.startswith("https://") and BUCKET in url.url
    assert url.campos["key"] == CLAVE
    assert url.caduca_en == AHORA + timedelta(seconds=SEGUNDOS_DE_VALIDEZ)
    assert SEGUNDOS_DE_VALIDEZ == 300  # 5 minutos (revisión S-B1)
    politica = json.loads(base64.b64decode(url.campos["policy"]))
    condiciones = politica["conditions"]
    assert ["content-length-range", 1, 1024] in condiciones
    assert {"key": CLAVE} in condiciones
    assert {"bucket": BUCKET} in condiciones


def test_leer_y_borrar(cliente_s3: S3Client) -> None:
    almacen = AlmacenS3(cliente_s3, BUCKET)
    etag = etag_de(cliente_s3, b"fecha;concepto;importe\n")

    assert almacen.leer(CLAVE, 1024, etag) == b"fecha;concepto;importe\n"
    almacen.borrar(CLAVE)
    assert almacen.leer(CLAVE, 1024, etag) is None
    almacen.borrar(CLAVE)  # borrar lo que no existe no es un error


def test_un_archivo_mayor_que_el_maximo(cliente_s3: S3Client) -> None:
    etag = etag_de(cliente_s3, b"x" * 11)

    with pytest.raises(ArchivoDemasiadoGrande):
        AlmacenS3(cliente_s3, BUCKET).leer(CLAVE, 10, etag)


def test_leer_otra_version_del_archivo(cliente_s3: S3Client) -> None:
    """If-Match: si el objeto se ha vuelto a subir, no se lee el nuevo (revisión S-B1)."""
    primero = etag_de(cliente_s3, b"fecha;concepto;importe\n")
    etag_de(cliente_s3, b"fecha;concepto;importe\n01/12/2026;OTRO;-1,00\n")

    with pytest.raises(ArchivoCambiado):
        AlmacenS3(cliente_s3, BUCKET).leer(CLAVE, 1024, primero)


def test_el_etag_con_o_sin_comillas(cliente_s3: S3Client) -> None:
    etag = etag_de(cliente_s3, b"abc")

    assert AlmacenS3(cliente_s3, BUCKET).leer(CLAVE, 1024, f'"{etag}"') == b"abc"


def etag_de(cliente_s3: S3Client, datos: bytes) -> str:
    """Sube `datos` a CLAVE y devuelve su etag sin comillas, como lo trae el evento de S3."""
    return cliente_s3.put_object(Bucket=BUCKET, Key=CLAVE, Body=datos)["ETag"].strip('"')
