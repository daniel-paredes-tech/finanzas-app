"""Handler de `finanzas-importacion-api` (ADR 0020) con eventos HTTP API reales y moto."""

import base64
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_s3.client import S3Client

from contextos.importacion.entrada import api
from contextos.importacion.infraestructura.repositorio_importaciones_dynamodb import (
    RepositorioDeImportacionesDynamoDB,
)
from tests.integracion.eventos_http import USUARIO, Respuesta, evento
from tests.integracion.importacion.conftest import BUCKET

Llamar = Callable[..., Respuesta]
Errores = Callable[[str, Any], list[str]]
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
OTRO_ID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
CLAVE = "11111111-2222-4333-8444-555555555555"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"


@dataclass
class ContextoFalso:
    function_name: str = "finanzas-importacion-api"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-importacion-api"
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
    monkeypatch.setenv("BUCKET_IMPORTACIONES", BUCKET)
    api._app.cache_clear()

    def invocar(metodo: str, ruta: str, **opciones: Any) -> Respuesta:
        return Respuesta.de(api.handler(evento(metodo, ruta, **opciones), ContextoFalso()))

    yield invocar
    api._app.cache_clear()


def pedir(llamar: Llamar, id_: str = ID, clave: str = CLAVE, **opciones: Any) -> Respuesta:
    return llamar(
        "POST",
        "/v1/importaciones/url-subida",
        cuerpo={"id": id_},
        cabeceras={"Idempotency-Key": clave},
        **opciones,
    )


def es_problema(respuesta: Respuesta, errores: Errores, status: int, codigo: str) -> bool:
    return (
        respuesta.status == status
        and respuesta.cabeceras["content-type"] == "application/problem+json"
        and errores("Problema", respuesta.cuerpo) == []
        and respuesta.cuerpo["type"] == f"urn:finanzas:problema:{codigo}"
    )


def test_pedir_la_url_de_subida(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = pedir(llamar)

    assert respuesta.status == 201
    assert errores_de_esquema("UrlDeSubida", respuesta.cuerpo) == []
    assert respuesta.cuerpo["id"] == ID
    assert respuesta.cuerpo["campos"]["key"] == f"{USUARIO}/{ID}.csv"
    politica = json.loads(base64.b64decode(respuesta.cuerpo["campos"]["policy"]))
    assert ["content-length-range", 1, 1048576] in politica["conditions"]


def test_repetir_con_la_misma_clave_da_la_misma_respuesta_sin_gastar_cupo(
    llamar: Llamar, cliente_dynamodb: DynamoDBClient
) -> None:
    primera = pedir(llamar)
    segunda = pedir(llamar)

    assert segunda.status == 201 and segunda.cuerpo == primera.cuerpo
    for n, id_ in enumerate([OTRO_ID, "5d6e7f80-1a2b-4c3d-9e4f-5a6b7c8d9e0f"]):
        assert pedir(llamar, id_, f"2222222{n}-2222-4333-8444-555555555555").status == 201


def test_la_cuarta_del_dia_da_409_limite(llamar: Llamar, errores_de_esquema: Errores) -> None:
    ids = [
        ID,
        OTRO_ID,
        "5d6e7f80-1a2b-4c3d-9e4f-5a6b7c8d9e0f",
        "6e7f8091-2b3c-4d4e-8f50-6b7c8d9e0f1a",
    ]
    respuestas = [
        pedir(llamar, id_, f"3333333{n}-2222-4333-8444-555555555555") for n, id_ in enumerate(ids)
    ]

    assert [r.status for r in respuestas[:3]] == [201, 201, 201]
    assert es_problema(respuestas[3], errores_de_esquema, 409, "limite-alcanzado")


def test_un_id_ya_usado_con_otra_clave_da_409_conflicto(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    pedir(llamar)

    respuesta = pedir(llamar, clave="44444444-2222-4333-8444-555555555555")

    assert es_problema(respuesta, errores_de_esquema, 409, "conflicto")


@pytest.mark.parametrize("cuerpo", [{}, {"id": "no-uuid"}, {"id": ID, "usuario": "otro"}])
def test_un_cuerpo_no_valido_da_400(
    llamar: Llamar, errores_de_esquema: Errores, cuerpo: Any
) -> None:
    respuesta = llamar(
        "POST", "/v1/importaciones/url-subida", cuerpo=cuerpo, cabeceras={"Idempotency-Key": CLAVE}
    )

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")


def test_obtener_la_importacion(llamar: Llamar, errores_de_esquema: Errores) -> None:
    pedir(llamar)

    respuesta = llamar("GET", f"/v1/importaciones/{ID}")

    assert respuesta.status == 200
    assert errores_de_esquema("Importacion", respuesta.cuerpo) == []
    assert (respuesta.cuerpo["estado"], respuesta.cuerpo["filasTotales"]) == (
        "ESPERANDO_ARCHIVO",
        0,
    )


def test_la_importacion_de_otra_persona_no_existe(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    pedir(llamar)

    respuesta = llamar("GET", f"/v1/importaciones/{ID}", usuario=OTRO_USUARIO)

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")


def test_un_id_de_ruta_no_valido_da_400(llamar: Llamar, errores_de_esquema: Errores) -> None:
    assert es_problema(llamar("GET", "/v1/importaciones/x"), errores_de_esquema, 400, "validacion")


def test_el_cupo_diario_de_la_api_tambien_se_aplica(
    llamar: Llamar, errores_de_esquema: Errores, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CUPO_LECTURAS_DIA", "1")
    assert llamar("GET", f"/v1/importaciones/{ID}").status == 404

    assert es_problema(
        llamar("GET", f"/v1/importaciones/{ID}"), errores_de_esquema, 429, "cupo-agotado"
    )


def test_una_importacion_completada_trae_su_informe(
    llamar: Llamar, cliente_dynamodb: DynamoDBClient, errores_de_esquema: Errores
) -> None:
    from datetime import UTC, date, datetime

    from contextos.importacion.dominio.extracto import ErrorDeFila
    from contextos.importacion.dominio.importacion import Estado, Informe, PosibleDuplicada

    pedir(llamar)
    repositorio = RepositorioDeImportacionesDynamoDB(cliente_dynamodb, "finanzas-datos-test")
    repositorio.empezar_proceso(USUARIO, ID, "etag-1", datetime.now(UTC))
    informe = Informe(
        filas_totales=3,
        nuevas=2,
        ya_importadas=0,
        posibles_duplicadas=(PosibleDuplicada(2, date(2026, 11, 28), 2340, "SÚPER", "tx-1"),),
        errores=(ErrorDeFila(3, "La fecha no es válida."),),
    )
    repositorio.terminar(USUARIO, ID, Estado.COMPLETADA, informe, datetime.now(UTC))

    respuesta = llamar("GET", f"/v1/importaciones/{ID}")

    assert errores_de_esquema("Importacion", respuesta.cuerpo) == []
    assert respuesta.cuerpo["posiblesDuplicadas"] == [
        {
            "fila": 2,
            "fecha": "2026-11-28",
            "importeCentimos": 2340,
            "concepto": "SÚPER",
            "parecidaA": "tx-1",
        }
    ]
    assert respuesta.cuerpo["errores"] == [{"fila": 3, "motivo": "La fecha no es válida."}]
    assert respuesta.cuerpo["motivoRechazo"] is None
