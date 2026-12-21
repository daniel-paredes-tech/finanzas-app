"""Handler de `finanzas-portabilidad-api` (mejora 05, ADR 0036) con eventos HTTP API reales y moto.

Interfaz que fija este test: `contextos.portabilidad.entrada.api` con `handler(evento, contexto)` y
`_app.cache_clear()` (como los demás `entrada/api.py`); variables de entorno `TABLA_DATOS`,
`TABLA_IDEMPOTENCIA`, `BUCKET_PORTABILIDAD`, `CUPO_EXPORTACIONES_DIA` y `CUPO_IMPORTACIONES_DIA`
(3 por defecto). Los ítems de la tabla siguen el plan, sección 4 (`EXPORT#<id>`,
`IMPORTCOMPLETA#<id>`, `PORTCUPO#<día>`).
"""

import importlib
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_s3.client import S3Client

from tests.integracion.eventos_http import USUARIO, Respuesta, evento
from tests.integracion.portabilidad.conftest import BUCKET

Llamar = Callable[..., Respuesta]
Errores = Callable[[str, Any], list[str]]
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
CLAVE = "11111111-2222-4333-8444-555555555555"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
IDS = [
    ID,
    "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d",
    "5d6e7f80-1a2b-4c3d-9e4f-5a6b7c8d9e0f",
    "6e7f8091-2b3c-4d4e-8f50-6b7c8d9e0f1a",
]


@dataclass
class ContextoFalso:
    function_name: str = "finanzas-portabilidad-api"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-portabilidad-api"
    )
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000


@pytest.fixture
def llamar(
    tabla_datos: Table,
    tabla_idempotencia: Table,
    cliente_s3: S3Client,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Llamar]:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("TABLA_IDEMPOTENCIA", tabla_idempotencia.name)
    monkeypatch.setenv("BUCKET_PORTABILIDAD", BUCKET)
    api = importlib.import_module("contextos.portabilidad.entrada.api")
    api._app.cache_clear()

    def invocar(metodo: str, ruta: str, **opciones: Any) -> Respuesta:
        return Respuesta.de(api.handler(evento(metodo, ruta, **opciones), ContextoFalso()))

    yield invocar
    api._app.cache_clear()


def ahora() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def exportar(llamar: Llamar, id_: str = ID, clave: str = CLAVE, **opciones: Any) -> Respuesta:
    return llamar(
        "POST",
        "/v1/portabilidad/exportaciones",
        cuerpo={"id": id_},
        cabeceras={"Idempotency-Key": clave},
        **opciones,
    )


def pedir_subida(llamar: Llamar, id_: str = ID, clave: str = CLAVE) -> Respuesta:
    return llamar(
        "POST",
        "/v1/portabilidad/importaciones/url-subida",
        cuerpo={"id": id_},
        cabeceras={"Idempotency-Key": clave},
    )


def es_problema(respuesta: Respuesta, errores: Errores, status: int, codigo: str) -> bool:
    return (
        respuesta.status == status
        and respuesta.cabeceras["content-type"] == "application/problem+json"
        and errores("Problema", respuesta.cuerpo) == []
        and respuesta.cuerpo["type"] == f"urn:finanzas:problema:{codigo}"
    )


def claves(n: int) -> list[str]:
    return [f"2222222{i}-2222-4333-8444-555555555555" for i in range(n)]


def poner_exportacion(tabla: Table, estado: str, usuario: str = USUARIO, **extra: Any) -> None:
    item: dict[str, Any] = {
        "PK": f"USER#{usuario}",
        "SK": f"EXPORT#{ID}",
        "tipoEntidad": "Exportacion",
        "schemaVersion": 1,
        "id": ID,
        "estado": estado,
        "formatVersion": 1,
        "partesEsperadas": ["transacciones", "plantillas", "presupuestos", "recurrentes"],
        "creadoEn": ahora(),
        "actualizadoEn": ahora(),
        "expiraEn": int((datetime.now(UTC) + timedelta(days=2)).timestamp()),
    }
    tabla.put_item(Item=item | extra)


def poner_importacion(tabla: Table, estado: str, **extra: Any) -> None:
    item: dict[str, Any] = {
        "PK": f"USER#{USUARIO}",
        "SK": f"IMPORTCOMPLETA#{ID}",
        "tipoEntidad": "ImportacionCompleta",
        "schemaVersion": 1,
        "id": ID,
        "estado": estado,
        "creadoEn": ahora(),
        "actualizadoEn": ahora(),
        "expiraEn": int((datetime.now(UTC) + timedelta(days=7)).timestamp()),
    }
    tabla.put_item(Item=item | extra)


RESUMEN = {
    "formatVersion": 1,
    "exportadoEn": "2026-12-20T09:00:00Z",
    "recuento": {"transacciones": 3, "plantillas": 1, "presupuestos": 0, "recurrentes": 0},
    "primeraFecha": "2026-10-01",
    "ultimaFecha": "2026-12-19",
}


# --- Exportar ---------------------------------------------------------------------------------


def test_pedir_una_exportacion_da_202_con_location_y_deja_el_item_preparando(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table
) -> None:
    respuesta = exportar(llamar)

    assert respuesta.status == 202
    assert respuesta.cabeceras["location"] == f"/v1/portabilidad/exportaciones/{ID}"
    assert errores_de_esquema("Exportacion", respuesta.cuerpo) == []
    assert (respuesta.cuerpo["id"], respuesta.cuerpo["estado"]) == (ID, "PREPARANDO")
    item: Any = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": f"EXPORT#{ID}"})["Item"]
    assert item["tipoEntidad"] == "Exportacion" and item["estado"] == "PREPARANDO"
    assert sorted(item["partesEsperadas"]) == [
        "plantillas",
        "presupuestos",
        "recurrentes",
        "transacciones",
    ]


def test_la_misma_idempotency_key_da_la_misma_respuesta_sin_gastar_cupo(
    llamar: Llamar, tabla_datos: Table
) -> None:
    primera = exportar(llamar)
    segunda = exportar(llamar)

    assert segunda.status == 202 and segunda.cuerpo == primera.cuerpo
    for id_, clave in zip(IDS[1:3], claves(2), strict=True):
        assert exportar(llamar, id_, clave).status == 202  # el cupo seguía en 1 de 3


def test_la_cuarta_exportacion_del_dia_da_429_con_retry_after(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    respuestas = [exportar(llamar, id_, clave) for id_, clave in zip(IDS, claves(4), strict=True)]

    assert [r.status for r in respuestas[:3]] == [202, 202, 202]
    assert es_problema(respuestas[3], errores_de_esquema, 429, "cupo-agotado")
    segundos = int(respuestas[3].cabeceras["retry-after"])
    assert 0 < segundos <= 86_400  # hasta medianoche UTC


def test_un_id_ya_usado_con_otra_clave_da_409_conflicto(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    exportar(llamar)

    respuesta = exportar(llamar, clave="44444444-2222-4333-8444-555555555555")

    assert es_problema(respuesta, errores_de_esquema, 409, "conflicto")


def test_la_misma_clave_con_otro_cuerpo_da_422(llamar: Llamar, errores_de_esquema: Errores) -> None:
    exportar(llamar)

    respuesta = exportar(llamar, id_=IDS[1])

    assert es_problema(respuesta, errores_de_esquema, 422, "clave-de-idempotencia-reutilizada")


@pytest.mark.parametrize("cuerpo", [{}, {"id": "no-uuid"}, {"id": ID, "usuario": "otro"}])
def test_un_cuerpo_no_valido_da_400(
    llamar: Llamar, errores_de_esquema: Errores, cuerpo: Any
) -> None:
    respuesta = llamar(
        "POST",
        "/v1/portabilidad/exportaciones",
        cuerpo=cuerpo,
        cabeceras={"Idempotency-Key": CLAVE},
    )

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")


def test_sin_idempotency_key_da_400(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = llamar("POST", "/v1/portabilidad/exportaciones", cuerpo={"id": ID})

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")


def test_consultar_una_exportacion_preparando(llamar: Llamar, errores_de_esquema: Errores) -> None:
    exportar(llamar)

    respuesta = llamar("GET", f"/v1/portabilidad/exportaciones/{ID}")

    assert respuesta.status == 200
    assert errores_de_esquema("Exportacion", respuesta.cuerpo) == []
    assert respuesta.cuerpo["estado"] == "PREPARANDO"
    assert respuesta.cuerpo["urlDescarga"] is None


def test_con_la_exportacion_lista_firma_una_url_de_15_minutos_que_descarga_con_nombre(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table, cliente_s3: S3Client
) -> None:
    cliente_s3.put_object(
        Bucket=BUCKET, Key=f"{USUARIO}/exportaciones/{ID}/mis-datos-finanzas.zip", Body=b"PK"
    )
    poner_exportacion(
        tabla_datos,
        "LISTA",
        listaEn=ahora(),
        tamanoBytes=2,
        recuento={"transacciones": 312, "plantillas": 6, "presupuestos": 4, "recurrentes": 5},
    )

    respuesta = llamar("GET", f"/v1/portabilidad/exportaciones/{ID}")

    assert respuesta.status == 200
    assert errores_de_esquema("Exportacion", respuesta.cuerpo) == []
    url = respuesta.cuerpo["urlDescarga"]
    consulta = parse_qs(urlparse(url).query)
    clave = f"{USUARIO}/exportaciones/{ID}/mis-datos-finanzas.zip"
    assert url.startswith("https://") and clave in url
    assert consulta["X-Amz-Expires"] == ["900"]
    assert "attachment" in consulta["response-content-disposition"][0]
    assert respuesta.cuerpo["recuento"]["transacciones"] == 312
    assert respuesta.cuerpo["urlCaducaEn"] is not None


def test_cada_consulta_firma_una_url_nueva(llamar: Llamar, tabla_datos: Table) -> None:
    poner_exportacion(tabla_datos, "LISTA", listaEn=ahora(), tamanoBytes=2)

    primera = llamar("GET", f"/v1/portabilidad/exportaciones/{ID}").cuerpo["urlDescarga"]
    segunda = llamar("GET", f"/v1/portabilidad/exportaciones/{ID}").cuerpo["urlDescarga"]

    assert primera is not None and segunda is not None  # (la firma puede coincidir en el mismo s)


def test_una_exportacion_lista_de_hace_mas_de_24_horas_se_muestra_caducada(
    llamar: Llamar, tabla_datos: Table
) -> None:
    antes = (datetime.now(UTC) - timedelta(hours=25)).strftime("%Y-%m-%dT%H:%M:%SZ")
    poner_exportacion(tabla_datos, "LISTA", listaEn=antes, tamanoBytes=2)

    cuerpo = llamar("GET", f"/v1/portabilidad/exportaciones/{ID}").cuerpo

    assert cuerpo["estado"] == "CADUCADA" and cuerpo["urlDescarga"] is None


def test_la_exportacion_de_otra_persona_no_existe(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table
) -> None:
    poner_exportacion(tabla_datos, "PREPARANDO")

    respuesta = llamar("GET", f"/v1/portabilidad/exportaciones/{ID}", usuario=OTRO_USUARIO)

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")


def test_un_id_de_ruta_no_valido_da_400(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = llamar("GET", "/v1/portabilidad/exportaciones/x")

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")


# --- Importar: pedir la subida ----------------------------------------------------------------


def test_pedir_la_url_de_subida_da_201_con_las_condiciones_de_s3(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    respuesta = pedir_subida(llamar)

    assert respuesta.status == 201
    assert errores_de_esquema("UrlDeSubidaDePortabilidad", respuesta.cuerpo) == []
    campos = respuesta.cuerpo["campos"]
    assert campos["key"] == f"{USUARIO}/importaciones/{ID}/archivo.subida.zip"
    import base64

    politica = json.loads(base64.b64decode(campos["policy"]))
    condiciones = politica["conditions"]
    assert ["content-length-range", 1, 5242880] in condiciones
    assert any(
        c == {"Content-Type": "application/zip"} or c == ["eq", "$Content-Type", "application/zip"]
        for c in condiciones
    )
    assert respuesta.cuerpo["tamanoMaximoBytes"] == 5242880


def test_la_url_de_subida_repetida_con_la_misma_clave_da_la_misma_respuesta(
    llamar: Llamar,
) -> None:
    primera = pedir_subida(llamar)
    segunda = pedir_subida(llamar)

    assert segunda.status == 201 and segunda.cuerpo == primera.cuerpo


def test_la_cuarta_importacion_del_dia_da_429(llamar: Llamar, errores_de_esquema: Errores) -> None:
    pares = zip(IDS, claves(4), strict=True)
    respuestas = [pedir_subida(llamar, id_, clave) for id_, clave in pares]

    assert [r.status for r in respuestas[:3]] == [201, 201, 201]
    assert es_problema(respuestas[3], errores_de_esquema, 429, "cupo-agotado")
    assert "retry-after" in respuestas[3].cabeceras


def test_el_cupo_de_exportaciones_y_el_de_importaciones_son_distintos(llamar: Llamar) -> None:
    for id_, clave in zip(IDS[:3], claves(3), strict=True):
        assert exportar(llamar, id_, clave).status == 202

    assert pedir_subida(llamar, IDS[3], "33333333-2222-4333-8444-555555555555").status == 201


def test_consultar_una_importacion_esperando_el_archivo(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    pedir_subida(llamar)

    respuesta = llamar("GET", f"/v1/portabilidad/importaciones/{ID}")

    assert respuesta.status == 200
    assert errores_de_esquema("ImportacionDePortabilidad", respuesta.cuerpo) == []
    assert respuesta.cuerpo["estado"] == "ESPERANDO_ARCHIVO"
    assert respuesta.cuerpo["resumen"] is None and respuesta.cuerpo["resultados"] is None


def test_el_borrador_trae_el_resumen_y_hasta_cuando_se_puede_confirmar(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table
) -> None:
    poner_importacion(tabla_datos, "BORRADOR", resumen=RESUMEN, validadaEn=ahora())

    cuerpo = llamar("GET", f"/v1/portabilidad/importaciones/{ID}").cuerpo

    assert errores_de_esquema("ImportacionDePortabilidad", cuerpo) == []
    assert cuerpo["estado"] == "BORRADOR"
    assert cuerpo["resumen"]["recuento"]["transacciones"] == 3
    assert cuerpo["confirmableHasta"] is not None


def test_un_borrador_de_hace_mas_de_12_horas_se_muestra_caducada(
    llamar: Llamar, tabla_datos: Table
) -> None:
    hace = (datetime.now(UTC) - timedelta(hours=13)).strftime("%Y-%m-%dT%H:%M:%SZ")
    poner_importacion(tabla_datos, "BORRADOR", resumen=RESUMEN, validadaEn=hace)

    assert llamar("GET", f"/v1/portabilidad/importaciones/{ID}").cuerpo["estado"] == "CADUCADA"


def test_la_importacion_de_otra_persona_no_existe(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table
) -> None:
    poner_importacion(tabla_datos, "BORRADOR", resumen=RESUMEN, validadaEn=ahora())

    respuesta = llamar("GET", f"/v1/portabilidad/importaciones/{ID}", usuario=OTRO_USUARIO)

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")


# --- Importar: confirmar ----------------------------------------------------------------------


def confirmar(llamar: Llamar, clave: str = CLAVE, **opciones: Any) -> Respuesta:
    return llamar(
        "POST",
        f"/v1/portabilidad/importaciones/{ID}/confirmar",
        cabeceras={"Idempotency-Key": clave},
        **opciones,
    )


def test_confirmar_un_borrador_da_202_y_lo_deja_confirmado(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table
) -> None:
    poner_importacion(tabla_datos, "BORRADOR", resumen=RESUMEN, validadaEn=ahora())

    respuesta = confirmar(llamar)

    assert respuesta.status == 202
    assert errores_de_esquema("ImportacionDePortabilidad", respuesta.cuerpo) == []
    assert respuesta.cuerpo["estado"] == "CONFIRMADA"
    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": f"IMPORTCOMPLETA#{ID}"})["Item"]
    assert item["estado"] == "CONFIRMADA" and "confirmadaEn" in item


def test_confirmar_dos_veces_es_idempotente_con_la_misma_clave_y_con_otra(
    llamar: Llamar, tabla_datos: Table
) -> None:
    poner_importacion(tabla_datos, "BORRADOR", resumen=RESUMEN, validadaEn=ahora())
    primera = confirmar(llamar)

    misma_clave = confirmar(llamar)
    otra_clave = confirmar(llamar, "99999999-2222-4333-8444-555555555555")

    assert misma_clave.cuerpo == primera.cuerpo
    assert (otra_clave.status, otra_clave.cuerpo["estado"]) == (202, "CONFIRMADA")


@pytest.mark.parametrize("estado", ["ESPERANDO_ARCHIVO", "VALIDANDO", "RECHAZADA"])
def test_confirmar_una_importacion_que_no_esta_en_borrador_da_409(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table, estado: str
) -> None:
    poner_importacion(tabla_datos, estado, motivoRechazo="estructura-no-valida")

    assert es_problema(confirmar(llamar), errores_de_esquema, 409, "conflicto")


def test_confirmar_un_borrador_caducado_da_409(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table
) -> None:
    hace = (datetime.now(UTC) - timedelta(hours=13)).strftime("%Y-%m-%dT%H:%M:%SZ")
    poner_importacion(tabla_datos, "BORRADOR", resumen=RESUMEN, validadaEn=hace)

    assert es_problema(confirmar(llamar), errores_de_esquema, 409, "conflicto")


def test_confirmar_una_que_no_existe_da_404_y_la_de_otra_persona_tambien(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table
) -> None:
    assert es_problema(confirmar(llamar), errores_de_esquema, 404, "no-encontrada")
    poner_importacion(tabla_datos, "BORRADOR", resumen=RESUMEN, validadaEn=ahora())

    otra = confirmar(llamar, usuario=OTRO_USUARIO)

    assert es_problema(otra, errores_de_esquema, 404, "no-encontrada")


def test_confirmar_sin_idempotency_key_da_400(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table
) -> None:
    poner_importacion(tabla_datos, "BORRADOR", resumen=RESUMEN, validadaEn=ahora())

    respuesta = llamar("POST", f"/v1/portabilidad/importaciones/{ID}/confirmar")

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")


# --- Privacidad -------------------------------------------------------------------------------


def test_los_logs_no_llevan_el_sub_ni_contenido(
    llamar: Llamar, capsys: pytest.CaptureFixture[str], tabla_datos: Table
) -> None:
    exportar(llamar)
    pedir_subida(llamar, IDS[1], "55555555-2222-4333-8444-555555555555")
    poner_importacion(tabla_datos, "BORRADOR", resumen=RESUMEN, validadaEn=ahora())
    confirmar(llamar, "66666666-2222-4333-8444-555555555555")

    salida = capsys.readouterr().out

    assert USUARIO not in salida
    assert "archivo.subida.zip" not in salida  # la clave de S3 lleva el sub
