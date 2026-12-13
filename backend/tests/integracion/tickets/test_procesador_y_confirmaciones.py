"""Handlers de `finanzas-procesador-tickets` (SQS con notificaciones de S3) y de
`finanzas-tickets-eventos` (EventBridge), con moto y un extractor falso en lugar de Bedrock."""

import io
import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_s3.client import S3Client

from contextos.tickets.aplicacion.procesar_foto import ProcesarFoto
from contextos.tickets.dominio.lectura import LecturaDeTicket
from contextos.tickets.dominio.ticket import Estado, Ticket
from contextos.tickets.entrada import confirmaciones, procesador
from contextos.tickets.entrada.eventos_de_transaccion import EventoNoValido
from contextos.tickets.infraestructura.almacen_s3 import AlmacenS3
from contextos.tickets.infraestructura.repositorio_dynamodb import RepositorioDeTicketsDynamoDB
from tests.integracion.tickets.conftest import BUCKET
from tests.unit.tickets.dobles import ExtractorFalso
from tests.unit.tickets.fabricas import ID, USUARIO, datos_leidos

TABLA = "finanzas-datos-test"
CLAVE = f"{USUARIO}/{ID}.jpg"
CREADO = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)  # en el pasado: el consumidor usa el reloj real


@dataclass
class ContextoFalso:
    function_name: str = "finanzas-tickets"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-tickets"
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000


@pytest.fixture
def repo(cliente_dynamodb: DynamoDBClient) -> RepositorioDeTicketsDynamoDB:
    return RepositorioDeTicketsDynamoDB(cliente_dynamodb, TABLA)


@pytest.fixture
def extractor(
    repo: RepositorioDeTicketsDynamoDB, cliente_s3: S3Client, monkeypatch: pytest.MonkeyPatch
) -> Iterator[ExtractorFalso]:
    """El procesador real con un extractor falso: moto no imita Bedrock."""
    falso = ExtractorFalso()
    caso = ProcesarFoto(
        repo, AlmacenS3(cliente_s3, BUCKET), falso, lambda: datetime(2026, 12, 10, 9, 1, tzinfo=UTC)
    )
    procesador._caso_de_uso.cache_clear()
    monkeypatch.setattr(procesador, "_caso_de_uso", lambda: caso)
    yield falso


def mensaje(clave: str = CLAVE, id_mensaje: str = "m1") -> dict[str, Any]:
    notificacion = {
        "Records": [{"eventName": "ObjectCreated:Post", "s3": {"object": {"key": clave}}}]
    }
    return {"messageId": id_mensaje, "body": json.dumps(notificacion)}


def procesar(*registros: dict[str, Any]) -> dict[str, Any]:
    respuesta: dict[str, Any] = procesador.handler({"Records": list(registros)}, ContextoFalso())
    return respuesta


def con_foto(repo: RepositorioDeTicketsDynamoDB, cliente_s3: S3Client) -> None:
    repo.crear_con_cupo(USUARIO, Ticket.crear(ID, CREADO), CREADO.date(), 10)
    cliente_s3.put_object(Bucket=BUCKET, Key=CLAVE, Body=b"\xff\xd8 foto inventada")


# --- Procesador ---------------------------------------------------------------------------


def test_procesa_la_foto_y_deja_el_ticket_pendiente(
    repo: RepositorioDeTicketsDynamoDB, cliente_s3: S3Client, extractor: ExtractorFalso
) -> None:
    con_foto(repo, cliente_s3)

    assert procesar(mensaje()) == {"batchItemFailures": []}

    ticket = repo.obtener(USUARIO, ID)
    assert ticket is not None
    assert (ticket.estado, ticket.datos_extraidos) == (Estado.PENDIENTE, datos_leidos())
    assert extractor.recibidas == [b"\xff\xd8 foto inventada"]


def test_un_mensaje_repetido_no_vuelve_a_llamar_a_la_ia(
    repo: RepositorioDeTicketsDynamoDB, cliente_s3: S3Client, extractor: ExtractorFalso
) -> None:
    con_foto(repo, cliente_s3)

    procesar(mensaje(id_mensaje="m1"), mensaje(id_mensaje="m2"))

    assert len(extractor.recibidas) == 1


def test_un_fallo_pasajero_devuelve_solo_ese_mensaje_para_reintentar(
    repo: RepositorioDeTicketsDynamoDB, cliente_s3: S3Client, extractor: ExtractorFalso
) -> None:
    con_foto(repo, cliente_s3)
    extractor.error = TimeoutError("Bedrock no responde")

    respuesta = procesar(mensaje(id_mensaje="m1"), mensaje("no/es/una-clave.jpg", "m2"))

    assert respuesta == {"batchItemFailures": [{"itemIdentifier": "m1"}]}
    ticket = repo.obtener(USUARIO, ID)
    assert ticket is not None and ticket.estado is Estado.PROCESANDO


@pytest.mark.parametrize(
    "registro",
    [
        mensaje("otra-cosa.txt"),
        mensaje(f"{USUARIO}/no-es-uuid.jpg"),
        {"messageId": "m1", "body": json.dumps({"Event": "s3:TestEvent"})},
        {"messageId": "m1", "body": "no es json"},
    ],
    ids=["clave ajena", "id inválido", "mensaje de prueba de S3", "no es JSON"],
)
def test_lo_que_no_es_una_foto_nuestra_se_ignora(
    registro: dict[str, Any], extractor: ExtractorFalso
) -> None:
    assert procesar(registro) == {"batchItemFailures": []}
    assert extractor.recibidas == []


def test_una_foto_ilegible_queda_fallida(
    repo: RepositorioDeTicketsDynamoDB, cliente_s3: S3Client, extractor: ExtractorFalso
) -> None:
    con_foto(repo, cliente_s3)
    extractor.respuesta = LecturaDeTicket(legible=False)

    procesar(mensaje())

    ticket = repo.obtener(USUARIO, ID)
    assert ticket is not None and ticket.estado is Estado.FALLIDO


# --- Confirmaciones -----------------------------------------------------------------------


def evento_registrada(origen: str = "TICKET", origen_id: str = ID) -> dict[str, Any]:
    return {
        "id": "e1",
        "source": "finanzas.transacciones",
        "detail-type": "TransaccionRegistrada",
        "detail": {
            "version": 1,
            "usuarioId": USUARIO,
            "correlationId": "c1",
            "transaccion": {"id": origen_id, "origen": origen, "origenId": origen_id},
        },
    }


@pytest.fixture
def confirmar(cliente_dynamodb: DynamoDBClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("TABLA_DATOS", TABLA)
    confirmaciones._caso_de_uso.cache_clear()
    yield
    confirmaciones._caso_de_uso.cache_clear()


def test_confirma_el_ticket_de_la_transaccion(
    repo: RepositorioDeTicketsDynamoDB, confirmar: None
) -> None:
    ticket = Ticket.crear(ID, CREADO)
    repo.crear_con_cupo(USUARIO, ticket, CREADO.date(), 10)
    repo.guardar(USUARIO, ticket.leido(datos_leidos(), CREADO), 1)

    confirmaciones.handler(evento_registrada(), ContextoFalso())
    confirmaciones.handler(evento_registrada(), ContextoFalso())  # repetido: no hace nada

    confirmado = repo.obtener(USUARIO, ID)
    assert confirmado is not None
    assert (confirmado.estado, confirmado.version) == (Estado.CONFIRMADO, 3)


def test_una_transaccion_de_otro_origen_no_toca_nada(
    repo: RepositorioDeTicketsDynamoDB, confirmar: None
) -> None:
    repo.crear_con_cupo(USUARIO, Ticket.crear(ID, CREADO), CREADO.date(), 10)

    confirmaciones.handler(evento_registrada(origen="PLANTILLA"), ContextoFalso())

    assert repo.obtener(USUARIO, ID) == Ticket.crear(ID, CREADO)


@pytest.mark.parametrize(
    "cambio",
    [
        {"source": "otra.fuente"},
        {"detail-type": "TransaccionEliminada"},
        {"detail": {"version": 3, "usuarioId": USUARIO, "transaccion": {}}},
    ],
)
def test_un_evento_que_no_cumple_el_contrato_falla(confirmar: None, cambio: dict[str, Any]) -> None:
    with pytest.raises(EventoNoValido):
        confirmaciones.handler(evento_registrada() | cambio, ContextoFalso())


def test_un_origen_id_que_no_es_un_ticket_falla(confirmar: None) -> None:
    with pytest.raises(EventoNoValido):
        confirmaciones.handler(evento_registrada(origen_id="REC-x-2026-12"), ContextoFalso())


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    """Lo que escribe el Logger de Powertools del procesador (capsys no sirve: escribe en el
    stdout de cuando se importó el handler), como en tests/integracion/plantillas."""
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(procesador.logger.registered_formatter)
    procesador.logger.addHandler(manejador)
    yield salida
    logging.getLogger(procesador.logger.name).removeHandler(manejador)


def test_un_error_no_escribe_la_clave_de_la_foto_en_los_logs(
    repo: RepositorioDeTicketsDynamoDB,
    cliente_s3: S3Client,
    extractor: ExtractorFalso,
    logs: io.StringIO,
) -> None:
    # Revisión de seguridad de la etapa 8, R1: un error de AWS puede llevar la clave (con el
    # sub) en su mensaje. Se registra solo el tipo y el código.
    con_foto(repo, cliente_s3)
    extractor.error = RuntimeError(f"fallo leyendo s3://bucket/{CLAVE}")

    procesar(mensaje())

    salida = logs.getvalue()
    assert "Error al procesar la foto" in salida  # el log existe
    assert "RuntimeError" in salida
    assert USUARIO not in salida
