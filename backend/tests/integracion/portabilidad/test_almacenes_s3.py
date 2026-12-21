"""Los adaptadores S3 de portabilidad con moto (mejora 05, plan 3.3, 9.2 y 12.2; ADR 0036).

- `AlmacenS3` (contexto portabilidad): partes, ZIP, subida (con `IfMatch` del ETag y tope de
  tamaño), URL de descarga de 15 minutos con nombre de archivo, borrado de partes.
- `AlmacenDePartesS3` de cada contexto: su parte exportada, su parte importada, y su resultado con
  `IfNoneMatch="*"` (el primero gana). El rol de cada contexto no puede listar el bucket, así que
  una parte que no existe da 403 en vez de 404: las dos significan "no está".
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from botocore.exceptions import ClientError
from mypy_boto3_s3.client import S3Client

from contextos.plantillas.infraestructura.almacen_partes_s3 import (
    AlmacenDePartesS3 as AlmacenDePlantillas,
)
from contextos.portabilidad.aplicacion.almacen_de_portabilidad import (
    ArchivoCambiado,
    ArchivoDemasiadoGrande,
)
from contextos.portabilidad.infraestructura.almacen_s3 import AlmacenS3
from contextos.presupuestos.infraestructura.almacen_partes_s3 import (
    AlmacenDePartesS3 as AlmacenDePresupuestos,
)
from contextos.recurrentes.infraestructura.almacen_partes_s3 import (
    AlmacenDePartesS3 as AlmacenDeRecurrentes,
)
from contextos.transacciones.infraestructura.almacen_partes_s3 import (
    AlmacenDePartesS3 as AlmacenDeTransacciones,
)
from tests.integracion.portabilidad.conftest import BUCKET

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
AHORA = datetime(2026, 12, 20, 10, 0, 0, tzinfo=UTC)
PARTES = ("transacciones", "plantillas", "presupuestos", "recurrentes")
CON_IMPORTACION: dict[str, Any] = {
    "plantillas": AlmacenDePlantillas,
    "presupuestos": AlmacenDePresupuestos,
    "recurrentes": AlmacenDeRecurrentes,
}


def claves_del_bucket(cliente: S3Client) -> list[str]:
    respuesta = cliente.list_objects_v2(Bucket=BUCKET)
    return sorted(str(o["Key"]) for o in respuesta.get("Contents", []))


def contenido(cliente: S3Client, clave: str) -> bytes:
    return cliente.get_object(Bucket=BUCKET, Key=clave)["Body"].read()


class ClienteQueFalla:
    """Un cliente S3 que contesta con un error fijo y recuerda con qué se le llamó."""

    def __init__(self, codigo: str) -> None:
        self.codigo = codigo
        self.puestas: list[dict[str, Any]] = []

    def _error(self, operacion: str) -> ClientError:
        return ClientError({"Error": {"Code": self.codigo, "Message": "x"}}, operacion)

    def get_object(self, **parametros: Any) -> Any:
        raise self._error("GetObject")

    def put_object(self, **parametros: Any) -> Any:
        self.puestas.append(parametros)
        raise self._error("PutObject")


# --- AlmacenS3 de portabilidad ----------------------------------------------------------------


@pytest.fixture
def almacen(cliente_s3: S3Client) -> AlmacenS3:
    return AlmacenS3(cliente_s3, BUCKET)


def test_las_partes_presentes_son_las_de_esa_exportacion_y_no_otras(
    almacen: AlmacenS3, cliente_s3: S3Client
) -> None:
    for contexto in ("transacciones", "plantillas"):
        cliente_s3.put_object(
            Bucket=BUCKET, Key=f"{USUARIO}/exportaciones/{ID}/{contexto}.parte.json", Body=b"{}"
        )
    de_otro = f"{OTRO}/exportaciones/{ID}/recurrentes.parte.json"
    cliente_s3.put_object(Bucket=BUCKET, Key=de_otro, Body=b"{}")
    el_zip = f"{USUARIO}/exportaciones/{ID}/mis-datos-finanzas.zip"
    cliente_s3.put_object(Bucket=BUCKET, Key=el_zip, Body=b"PK")

    assert almacen.partes_presentes(USUARIO, ID) == {"transacciones", "plantillas"}
    assert almacen.partes_presentes(USUARIO, "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d") == frozenset()


def test_leer_una_parte_que_no_esta_da_none(almacen: AlmacenS3) -> None:
    assert almacen.leer_parte_exportada(USUARIO, ID, "plantillas") is None
    assert almacen.leer_parte_importada(USUARIO, ID, "plantillas") is None
    assert almacen.leer_resultado(USUARIO, ID, "plantillas") is None


def test_escribir_el_zip_lo_deja_con_su_tipo(almacen: AlmacenS3, cliente_s3: S3Client) -> None:
    almacen.escribir_zip(USUARIO, ID, b"PK\x03\x04")

    clave = f"{USUARIO}/exportaciones/{ID}/mis-datos-finanzas.zip"
    assert contenido(cliente_s3, clave) == b"PK\x03\x04"
    assert cliente_s3.head_object(Bucket=BUCKET, Key=clave)["ContentType"] == "application/zip"


def test_borrar_las_partes_exportadas_deja_el_zip_y_lo_de_otras_personas(
    almacen: AlmacenS3, cliente_s3: S3Client
) -> None:
    for contexto in PARTES:
        for persona in (USUARIO, OTRO):
            cliente_s3.put_object(
                Bucket=BUCKET, Key=f"{persona}/exportaciones/{ID}/{contexto}.parte.json", Body=b"{}"
            )
    almacen.escribir_zip(USUARIO, ID, b"PK")

    almacen.borrar_partes_exportadas(USUARIO, ID)
    almacen.borrar_partes_exportadas(USUARIO, ID)  # repetirlo no es un error

    quedan = claves_del_bucket(cliente_s3)
    assert f"{USUARIO}/exportaciones/{ID}/mis-datos-finanzas.zip" in quedan
    assert not any(c.startswith(USUARIO) and c.endswith(".parte.json") for c in quedan)
    assert len([c for c in quedan if c.startswith(OTRO)]) == 4


def test_la_url_de_descarga_vale_15_minutos_y_baja_con_nombre(almacen: AlmacenS3) -> None:
    firmada = almacen.url_de_descarga(USUARIO, ID, AHORA)

    consulta = parse_qs(urlparse(firmada.url).query)
    assert f"{USUARIO}/exportaciones/{ID}/mis-datos-finanzas.zip" in firmada.url
    assert consulta["X-Amz-Expires"] == ["900"]
    assert 'filename="mis-datos-finanzas.zip"' in consulta["response-content-disposition"][0]
    assert consulta["response-content-disposition"][0].startswith("attachment")
    assert (firmada.caduca_en - AHORA).total_seconds() == 900


def test_la_url_de_subida_fija_clave_tipo_y_tamano(almacen: AlmacenS3) -> None:
    firmada = almacen.url_de_subida(USUARIO, ID, 5_242_880, AHORA)

    assert firmada.campos is not None
    assert firmada.campos["key"] == f"{USUARIO}/importaciones/{ID}/archivo.subida.zip"
    assert firmada.campos["Content-Type"] == "application/zip"
    assert (firmada.caduca_en - AHORA).total_seconds() == 300


def subir(cliente: S3Client, datos: bytes) -> str:
    """Una subida con su ETag (sin comillas, como lo entrega el evento de S3)."""
    respuesta = cliente.put_object(
        Bucket=BUCKET,
        Key=f"{USUARIO}/importaciones/{ID}/archivo.subida.zip",
        Body=datos,
        ContentType="application/zip",
    )
    return str(respuesta["ETag"]).strip('"')


def test_leer_la_subida_con_su_etag_devuelve_esa_version(
    almacen: AlmacenS3, cliente_s3: S3Client
) -> None:
    etag = subir(cliente_s3, b"PK-contenido")

    assert almacen.leer_subida(USUARIO, ID, etag, 1000) == b"PK-contenido"


def test_leer_la_subida_sin_subida_da_none(almacen: AlmacenS3) -> None:
    assert almacen.leer_subida(USUARIO, ID, "0" * 32, 1000) is None


def test_si_la_subida_cambio_desde_el_evento_lanza_archivo_cambiado(
    almacen: AlmacenS3, cliente_s3: S3Client
) -> None:
    etag_viejo = subir(cliente_s3, b"primera version")
    subir(cliente_s3, b"segunda version, distinta")

    with pytest.raises(ArchivoCambiado):
        almacen.leer_subida(USUARIO, ID, etag_viejo, 1000)


def test_una_subida_mas_grande_que_el_tope_se_rechaza(
    almacen: AlmacenS3, cliente_s3: S3Client
) -> None:
    etag = subir(cliente_s3, b"x" * 11)

    with pytest.raises(ArchivoDemasiadoGrande):
        almacen.leer_subida(USUARIO, ID, etag, 10)


def test_una_subida_justo_en_el_tope_vale(almacen: AlmacenS3, cliente_s3: S3Client) -> None:
    etag = subir(cliente_s3, b"x" * 10)

    assert almacen.leer_subida(USUARIO, ID, etag, 10) == b"x" * 10


def test_borrar_la_subida_y_repetirlo(almacen: AlmacenS3, cliente_s3: S3Client) -> None:
    subir(cliente_s3, b"PK")

    almacen.borrar_subida(USUARIO, ID)
    almacen.borrar_subida(USUARIO, ID)

    assert claves_del_bucket(cliente_s3) == []


def test_las_partes_importadas_se_escriben_leen_y_borran(
    almacen: AlmacenS3, cliente_s3: S3Client
) -> None:
    for contexto in PARTES:
        almacen.escribir_parte_importada(USUARIO, ID, contexto, f'{{"c":"{contexto}"}}'.encode())

    assert almacen.leer_parte_importada(USUARIO, ID, "plantillas") == b'{"c":"plantillas"}'
    assert f"{USUARIO}/importaciones/{ID}/recurrentes.import.json" in claves_del_bucket(cliente_s3)

    almacen.borrar_partes_importadas(USUARIO, ID)

    assert claves_del_bucket(cliente_s3) == []


def test_leer_el_resultado_de_una_parte(almacen: AlmacenS3, cliente_s3: S3Client) -> None:
    cliente_s3.put_object(
        Bucket=BUCKET,
        Key=f"{USUARIO}/importaciones/{ID}/plantillas.resultado.json",
        Body=b'{"nuevas":1}',
    )

    assert almacen.leer_resultado(USUARIO, ID, "plantillas") == b'{"nuevas":1}'
    assert almacen.leer_resultado(USUARIO, ID, "recurrentes") is None


def test_otro_error_de_s3_no_se_traga(cliente_s3: S3Client) -> None:
    roto: Any = ClienteQueFalla("InternalError")

    with pytest.raises(ClientError):
        AlmacenS3(roto, BUCKET).leer_parte_exportada(USUARIO, ID, "plantillas")


# --- La parte exportada de cada contexto ------------------------------------------------------


@pytest.mark.parametrize("clase", [AlmacenDeTransacciones, *CON_IMPORTACION.values()], ids=PARTES)
def test_cada_contexto_escribe_su_parte_exportada_en_su_clave(
    clase: Any, cliente_s3: S3Client
) -> None:
    contexto = clase.__module__.split(".")[1]

    clase(cliente_s3, BUCKET).escribir_parte_exportada(USUARIO, ID, b'{"formatVersion":1}')

    clave = f"{USUARIO}/exportaciones/{ID}/{contexto}.parte.json"
    assert claves_del_bucket(cliente_s3) == [clave]
    assert contenido(cliente_s3, clave) == b'{"formatVersion":1}'
    assert cliente_s3.head_object(Bucket=BUCKET, Key=clave)["ContentType"] == "application/json"


def test_repetir_una_parte_exportada_la_reescribe(cliente_s3: S3Client) -> None:
    almacen = AlmacenDeTransacciones(cliente_s3, BUCKET)

    almacen.escribir_parte_exportada(USUARIO, ID, b'{"a":1}')
    almacen.escribir_parte_exportada(USUARIO, ID, b'{"a":2}')

    clave = f"{USUARIO}/exportaciones/{ID}/transacciones.parte.json"
    assert contenido(cliente_s3, clave) == b'{"a":2}'


# --- La parte importada y el resultado de plantillas, presupuestos y recurrentes --------------


@pytest.fixture(params=sorted(CON_IMPORTACION))
def contexto_con_importacion(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def test_leer_la_parte_importada_de_cada_contexto(
    contexto_con_importacion: str, cliente_s3: S3Client
) -> None:
    almacen = CON_IMPORTACION[contexto_con_importacion](cliente_s3, BUCKET)
    cliente_s3.put_object(
        Bucket=BUCKET,
        Key=f"{USUARIO}/importaciones/{ID}/{contexto_con_importacion}.import.json",
        Body=b'{"formatVersion":1}',
    )

    assert almacen.leer_parte_importada(USUARIO, ID) == b'{"formatVersion":1}'
    assert almacen.leer_parte_importada(USUARIO, "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d") is None


@pytest.mark.parametrize("codigo", ["NoSuchKey", "404", "AccessDenied", "403"])
def test_una_parte_que_no_esta_da_none_tambien_con_el_403_del_rol_sin_listar(
    contexto_con_importacion: str, codigo: str
) -> None:
    roto: Any = ClienteQueFalla(codigo)
    almacen = CON_IMPORTACION[contexto_con_importacion](roto, BUCKET)

    assert almacen.leer_parte_importada(USUARIO, ID) is None


@pytest.mark.parametrize(
    ("codigo", "avisos_esperados"),
    [("AccessDenied", ["AccessDenied"]), ("403", ["403"]), ("NoSuchKey", []), ("404", [])],
)
def test_el_403_avisa_solo_con_el_codigo_y_el_404_no_avisa(
    contexto_con_importacion: str, codigo: str, avisos_esperados: list[str]
) -> None:
    """Plan 18.3: el 403 sigue siendo "no está", pero deja un aviso por si falta un permiso."""
    avisos: list[str] = []
    roto: Any = ClienteQueFalla(codigo)
    almacen = CON_IMPORTACION[contexto_con_importacion](roto, BUCKET, avisos.append)

    assert almacen.leer_parte_importada(USUARIO, ID) is None
    assert avisos == avisos_esperados
    assert all(USUARIO not in aviso and ID not in aviso for aviso in avisos)


def test_otro_error_al_leer_la_parte_importada_se_propaga(contexto_con_importacion: str) -> None:
    roto: Any = ClienteQueFalla("InternalError")
    almacen = CON_IMPORTACION[contexto_con_importacion](roto, BUCKET)

    with pytest.raises(ClientError):
        almacen.leer_parte_importada(USUARIO, ID)


def test_el_resultado_se_escribe_una_vez_y_el_primero_gana(
    contexto_con_importacion: str, cliente_s3: S3Client
) -> None:
    almacen = CON_IMPORTACION[contexto_con_importacion](cliente_s3, BUCKET)

    primero = almacen.escribir_resultado(USUARIO, ID, b'{"nuevas":1}')
    segundo = almacen.escribir_resultado(USUARIO, ID, b'{"nuevas":99}')

    assert (primero, segundo) == (True, False)
    clave = f"{USUARIO}/importaciones/{ID}/{contexto_con_importacion}.resultado.json"
    assert contenido(cliente_s3, clave) == b'{"nuevas":1}'


def test_el_resultado_se_pide_con_if_none_match_asterisco(contexto_con_importacion: str) -> None:
    falso = ClienteQueFalla("PreconditionFailed")
    roto: Any = falso
    almacen = CON_IMPORTACION[contexto_con_importacion](roto, BUCKET)

    assert almacen.escribir_resultado(USUARIO, ID, b"{}") is False

    assert falso.puestas[0]["IfNoneMatch"] == "*"
    assert falso.puestas[0]["Key"].endswith(f"{contexto_con_importacion}.resultado.json")


@pytest.mark.parametrize(
    "codigo", ["PreconditionFailed", "412", "ConditionalRequestConflict", "409"]
)
def test_un_resultado_que_ya_existe_no_es_un_error(
    contexto_con_importacion: str, codigo: str
) -> None:
    roto: Any = ClienteQueFalla(codigo)

    assert (
        CON_IMPORTACION[contexto_con_importacion](roto, BUCKET).escribir_resultado(
            USUARIO, ID, b"{}"
        )
        is False
    )


@pytest.mark.parametrize("codigo", ["AccessDenied", "InternalError"])
def test_otro_error_al_escribir_el_resultado_se_propaga(
    contexto_con_importacion: str, codigo: str
) -> None:
    roto: Any = ClienteQueFalla(codigo)

    with pytest.raises(ClientError):
        CON_IMPORTACION[contexto_con_importacion](roto, BUCKET).escribir_resultado(
            USUARIO, ID, b"{}"
        )


def test_el_resultado_escrito_es_json_con_su_tipo(
    contexto_con_importacion: str, cliente_s3: S3Client
) -> None:
    almacen = CON_IMPORTACION[contexto_con_importacion](cliente_s3, BUCKET)
    cuerpo = json.dumps({"nuevas": 1, "yaExistian": 0, "noImportadas": 0, "motivos": []})

    almacen.escribir_resultado(USUARIO, ID, cuerpo.encode())

    clave = f"{USUARIO}/importaciones/{ID}/{contexto_con_importacion}.resultado.json"
    assert cliente_s3.head_object(Bucket=BUCKET, Key=clave)["ContentType"] == "application/json"
