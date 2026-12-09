"""Handler de `finanzas-tickets-api` (ADR 0024) con eventos HTTP API reales y moto."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_s3.client import S3Client

from contextos.tickets.dominio.ticket import LIMITE_DIARIO
from contextos.tickets.entrada import api
from contextos.tickets.infraestructura.repositorio_dynamodb import RepositorioDeTicketsDynamoDB
from tests.integracion.eventos_http import USUARIO, Respuesta, evento
from tests.integracion.tickets.conftest import BUCKET
from tests.unit.tickets.fabricas import datos_leidos, id_numero

Llamar = Callable[..., Respuesta]
Errores = Callable[[str, Any], list[str]]
ID = "7d4e3f2a-1b0c-4d9e-8f7a-6b5c4d3e2f1a"
CLAVE = "11111111-2222-4333-8444-555555555555"
OTRA_CLAVE = "66666666-7777-4888-9999-aaaaaaaaaaaa"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
RUTA = f"/v1/tickets/{ID}"


@dataclass
class ContextoFalso:
    function_name: str = "finanzas-tickets-api"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-tickets-api"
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
    monkeypatch.setenv("BUCKET_TICKETS", BUCKET)
    api._app.cache_clear()

    def invocar(metodo: str, ruta: str, **opciones: Any) -> Respuesta:
        return Respuesta.de(api.handler(evento(metodo, ruta, **opciones), ContextoFalso()))

    yield invocar
    api._app.cache_clear()


def pedir(llamar: Llamar, id_: str = ID, clave: str = CLAVE, **opciones: Any) -> Respuesta:
    return llamar(
        "POST",
        "/v1/tickets/url-subida",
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


# --- POST /v1/tickets/url-subida --------------------------------------------------------


def test_pedir_la_url_de_subida(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = pedir(llamar)

    assert respuesta.status == 201
    assert errores_de_esquema("UrlDeSubidaDeTicket", respuesta.cuerpo) == []
    assert respuesta.cuerpo["campos"]["key"] == f"{USUARIO}/{ID}.jpg"
    assert respuesta.cuerpo["campos"]["Content-Type"] == "image/jpeg"
    ticket = llamar("GET", RUTA)
    assert (ticket.status, ticket.cuerpo["estado"]) == (200, "PROCESANDO")


def test_repetir_con_la_misma_clave_no_gasta_otra_foto(llamar: Llamar, tabla_datos: Table) -> None:
    primera = pedir(llamar)
    segunda = pedir(llamar)

    assert segunda.status == 201
    assert segunda.cuerpo == primera.cuerpo
    cupo = tabla_datos.query(
        KeyConditionExpression="PK = :pk AND begins_with(SK, :sk)",
        ExpressionAttributeValues={":pk": f"USER#{USUARIO}", ":sk": "RECEIPTQUOTA#"},
    )["Items"]
    assert [c["fotos"] for c in cupo] == [1]


def test_la_foto_11_del_dia_es_429_con_retry_after(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    for n in range(LIMITE_DIARIO):
        assert pedir(llamar, id_=id_numero(n), clave=id_numero(100 + n)).status == 201

    respuesta = pedir(llamar, id_=id_numero(50), clave=OTRA_CLAVE)

    assert es_problema(respuesta, errores_de_esquema, 429, "cupo-agotado")
    assert 1 <= int(respuesta.cabeceras["retry-after"]) <= 86400


def test_el_mismo_id_con_otra_clave_es_409(llamar: Llamar, errores_de_esquema: Errores) -> None:
    pedir(llamar)

    assert es_problema(pedir(llamar, clave=OTRA_CLAVE), errores_de_esquema, 409, "conflicto")


@pytest.mark.parametrize("cuerpo", [{}, {"id": "123"}, {"id": ID, "s3Key": "otra/ruta.jpg"}])
def test_cuerpo_invalido_es_400(llamar: Llamar, errores_de_esquema: Errores, cuerpo: Any) -> None:
    respuesta = llamar(
        "POST", "/v1/tickets/url-subida", cuerpo=cuerpo, cabeceras={"Idempotency-Key": CLAVE}
    )

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")


# --- GET ----------------------------------------------------------------------------------


def test_listar_los_abiertos(
    llamar: Llamar, errores_de_esquema: Errores, cliente_dynamodb: DynamoDBClient
) -> None:
    pedir(llamar)
    pedir(llamar, id_=id_numero(1), clave=OTRA_CLAVE)
    repo = RepositorioDeTicketsDynamoDB(cliente_dynamodb, "finanzas-datos-test")
    ticket = repo.obtener(USUARIO, id_numero(1))
    assert ticket is not None
    leido = ticket.leido(datos_leidos(), ticket.creado_en)
    repo.guardar(USUARIO, leido.confirmar(ticket.creado_en), 1)

    respuesta = llamar("GET", "/v1/tickets")

    assert respuesta.status == 200
    assert errores_de_esquema("ListaDeTickets", respuesta.cuerpo) == []
    assert [t["id"] for t in respuesta.cuerpo["tickets"]] == [ID]  # el confirmado no sale
    assert respuesta.cuerpo["truncado"] is False


def test_obtener_con_etag_y_datos_leidos(
    llamar: Llamar, errores_de_esquema: Errores, cliente_dynamodb: DynamoDBClient
) -> None:
    pedir(llamar)
    repo = RepositorioDeTicketsDynamoDB(cliente_dynamodb, "finanzas-datos-test")
    ticket = repo.obtener(USUARIO, ID)
    assert ticket is not None
    repo.guardar(USUARIO, ticket.leido(datos_leidos(comercio=None), ticket.creado_en), 1)

    respuesta = llamar("GET", RUTA)

    assert respuesta.status == 200
    assert respuesta.cabeceras["etag"] == '"2"'
    assert errores_de_esquema("Ticket", respuesta.cuerpo) == []
    assert respuesta.cuerpo["datosExtraidos"] == {
        "fecha": "2026-12-05",
        "importeCentimos": 1579,
        "categoria": "ALIMENTACION",
        "metodoPago": "TARJETA",
    }


def test_el_ticket_de_otra_persona_no_existe(llamar: Llamar, errores_de_esquema: Errores) -> None:
    pedir(llamar)

    respuesta = llamar("GET", RUTA, usuario=OTRO_USUARIO)

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")


def test_un_id_invalido_en_la_ruta_es_400(llamar: Llamar, errores_de_esquema: Errores) -> None:
    assert es_problema(llamar("GET", "/v1/tickets/123"), errores_de_esquema, 400, "validacion")


# --- DELETE -------------------------------------------------------------------------------


def test_eliminar_borra_el_ticket_y_la_foto(llamar: Llamar, cliente_s3: S3Client) -> None:
    pedir(llamar)
    cliente_s3.put_object(Bucket=BUCKET, Key=f"{USUARIO}/{ID}.jpg", Body=b"foto")

    respuesta = llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'})

    assert respuesta.status == 204
    assert llamar("GET", RUTA).status == 404
    assert cliente_s3.list_objects_v2(Bucket=BUCKET).get("KeyCount") == 0


def test_eliminar_sin_if_match_es_428_y_con_uno_antiguo_412(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    pedir(llamar)

    assert es_problema(llamar("DELETE", RUTA), errores_de_esquema, 428, "falta-if-match")
    antiguo = llamar("DELETE", RUTA, cabeceras={"If-Match": '"7"'})
    assert es_problema(antiguo, errores_de_esquema, 412, "version-distinta")
    assert llamar("GET", RUTA).status == 200


def test_eliminar_el_de_otra_persona_es_404(llamar: Llamar, errores_de_esquema: Errores) -> None:
    pedir(llamar)

    respuesta = llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'}, usuario=OTRO_USUARIO)

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")
