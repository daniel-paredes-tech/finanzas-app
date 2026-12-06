"""El handler de `finanzas-publicador-eventos` de punta a punta en moto (ADR 0015).

Las escrituras las hace el repositorio real de transacciones, los registros se leen del stream de
la tabla de moto (como los entregaría Lambda) y lo publicado se lee de una cola SQS conectada al
bus. Cada evento se valida además contra su esquema de contratos/eventos/.
"""

import io
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

import boto3
import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_events.client import EventBridgeClient

from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.repositorio_dynamodb import (
    RepositorioDeTransaccionesDynamoDB,
)
from plataforma.publicador.entrada import handler
from tests.integracion.plataforma.conftest import BUS, REGION, LeerPublicados
from tests.unit.transacciones.aplicacion.fabricas import ID, INICIO, USUARIO, datos

Errores = Callable[[str, Any], list[str]]
DIA = date(2026, 12, 3)


@dataclass
class ContextoFalso:
    function_name: str = "finanzas-publicador-eventos"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-publicador-eventos"
    )
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000


@pytest.fixture
def invocar(
    cliente_eventos: EventBridgeClient, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[dict[str, Any]], dict[str, Any]]]:
    """Invoca el handler real, con sus dependencias construidas desde el entorno."""
    monkeypatch.setenv("BUS_EVENTOS", BUS)
    handler._caso_de_uso.cache_clear()
    yield lambda evento: handler.handler(evento, ContextoFalso())
    handler._caso_de_uso.cache_clear()


@pytest.fixture
def leer_stream(tabla_datos: Table) -> Callable[[], dict[str, Any]]:
    """Los registros nuevos del stream, en el formato del evento que Lambda entrega."""
    streams = boto3.client("dynamodbstreams", region_name=REGION)
    arn = tabla_datos.latest_stream_arn
    shard = streams.describe_stream(StreamArn=arn)["StreamDescription"]["Shards"][0]["ShardId"]
    iterador = streams.get_shard_iterator(
        StreamArn=arn, ShardId=shard, ShardIteratorType="TRIM_HORIZON"
    )["ShardIterator"]

    def leer() -> dict[str, Any]:
        nonlocal iterador
        respuesta = streams.get_records(ShardIterator=iterador)
        iterador = respuesta["NextShardIterator"]
        registros = []
        for registro in respuesta["Records"]:
            # boto3 convierte la marca de tiempo en datetime; Lambda la entrega en segundos.
            instante = registro["dynamodb"].get("ApproximateCreationDateTime", INICIO)
            assert isinstance(instante, datetime)
            registro["dynamodb"]["ApproximateCreationDateTime"] = instante.timestamp()
            registros.append(registro)
        return {"Records": registros}

    return leer


@pytest.fixture
def repositorio(cliente_dynamodb: DynamoDBClient) -> RepositorioDeTransaccionesDynamoDB:
    peticiones = iter(f"peticion-{n}" for n in range(1, 100))
    return RepositorioDeTransaccionesDynamoDB(
        cliente_dynamodb, "finanzas-datos-test", correlacion=lambda: next(peticiones)
    )


def test_alta_edicion_movimiento_y_baja(
    invocar: Callable[[dict[str, Any]], dict[str, Any]],
    leer_stream: Callable[[], dict[str, Any]],
    leer_publicados: LeerPublicados,
    repositorio: RepositorioDeTransaccionesDynamoDB,
    errores_de_evento: Errores,
) -> None:
    original = Transaccion.registrar(ID, datos(nota="Cena con Ana"), INICIO)
    repositorio.crear(USUARIO, original)  # peticion-1
    editada = original.editar(datos(importe_centimos=999), INICIO + timedelta(minutes=1))
    repositorio.guardar_edicion(USUARIO, DIA, editada, 1)  # peticion-2
    movida = editada.editar(datos(fecha="2026-11-30"), INICIO + timedelta(minutes=2))
    repositorio.guardar_edicion(USUARIO, DIA, movida, 2)  # peticion-3: REMOVE + INSERT
    repositorio.eliminar(USUARIO, date(2026, 11, 30), ID, 3)

    evento_lambda = leer_stream()
    respuesta = invocar(evento_lambda)

    assert respuesta == {"batchItemFailures": []}
    publicados = leer_publicados()
    nombres = [e["detail-type"] for e in publicados]
    assert sorted(nombres) == sorted(
        [
            "TransaccionRegistrada",
            "TransaccionModificada",
            "TransaccionEliminada",
            "TransaccionRegistrada",
            "TransaccionEliminada",
        ]
    )
    for evento in publicados:
        assert errores_de_evento(f"{evento['detail-type']}.v1", evento) == []
        assert evento["detail"]["usuarioId"] == USUARIO
        assert "Ana" not in str(evento)

    # Cada evento lleva el eventID de su registro: reintentar publicaría los mismos idEvento.
    ids_del_stream = {r["eventID"] for r in evento_lambda["Records"]}
    assert {e["detail"]["idEvento"] for e in publicados} == ids_del_stream

    por_version = {
        (e["detail-type"], (e["detail"].get("transaccion") or e["detail"]["despues"])["version"]): e
        for e in publicados
    }
    assert por_version[("TransaccionRegistrada", 1)]["detail"]["correlationId"] == "peticion-1"
    assert por_version[("TransaccionModificada", 2)]["detail"]["correlationId"] == "peticion-2"
    movimiento = por_version[("TransaccionRegistrada", 3)]["detail"]
    assert movimiento["correlationId"] == "peticion-3"
    assert movimiento["transaccion"]["fecha"] == "2026-11-30"
    # El borrado final lleva el de la última escritura (ADR 0015, limitación aceptada).
    assert por_version[("TransaccionEliminada", 3)]["detail"]["correlationId"] == "peticion-3"


def test_un_item_de_otro_tipo_no_publica_nada(
    invocar: Callable[[dict[str, Any]], dict[str, Any]],
    leer_stream: Callable[[], dict[str, Any]],
    leer_publicados: LeerPublicados,
    tabla_datos: Table,
) -> None:
    """En AWS no llegaría (filtro del mapeo); si llegara, se ignora sin fallar."""
    tabla_datos.put_item(
        Item={"PK": f"USER#{USUARIO}", "SK": "TAG#viaje#2026-12-03#x", "tipoEntidad": "Otra"}
    )

    assert invocar(leer_stream()) == {"batchItemFailures": []}
    assert leer_publicados() == []


def test_un_item_corrupto_para_el_lote_en_el(
    invocar: Callable[[dict[str, Any]], dict[str, Any]],
    leer_stream: Callable[[], dict[str, Any]],
    leer_publicados: LeerPublicados,
    repositorio: RepositorioDeTransaccionesDynamoDB,
    tabla_datos: Table,
) -> None:
    primera = Transaccion.registrar(ID, datos(), INICIO)
    repositorio.crear(USUARIO, primera)
    tabla_datos.put_item(
        Item={
            "PK": f"USER#{USUARIO}",
            "SK": "TX#2026-12-03#roto",
            "tipoEntidad": "Transaccion",
            "schemaVersion": 1,
        }
    )
    segunda = Transaccion.registrar("7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d", datos(), INICIO)
    repositorio.crear(USUARIO, segunda)
    evento_lambda = leer_stream()

    respuesta = invocar(evento_lambda)

    roto = evento_lambda["Records"][1]["dynamodb"]["SequenceNumber"]
    assert respuesta == {"batchItemFailures": [{"itemIdentifier": roto}]}
    publicados = leer_publicados()
    assert [e["detail"]["transaccion"]["id"] for e in publicados] == [ID]


def test_un_registro_sin_numero_de_secuencia_falla_el_lote_entero(
    invocar: Callable[[dict[str, Any]], dict[str, Any]],
    leer_stream: Callable[[], dict[str, Any]],
    repositorio: RepositorioDeTransaccionesDynamoDB,
) -> None:
    repositorio.crear(USUARIO, Transaccion.registrar(ID, datos(), INICIO))
    evento_lambda = leer_stream()
    del evento_lambda["Records"][0]["dynamodb"]["SequenceNumber"]

    with pytest.raises(RuntimeError):
        invocar(evento_lambda)


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    """Lo que escribe el Logger de Powertools (capsys no sirve: escribe en el stdout que había al
    importar el handler). Mismo truco que en tests/integracion/transacciones/test_api.py."""
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(handler.logger.registered_formatter)
    handler.logger.addHandler(manejador)
    yield salida
    logging.getLogger(handler.logger.name).removeHandler(manejador)


def test_los_logs_no_llevan_datos_de_la_persona(
    invocar: Callable[[dict[str, Any]], dict[str, Any]],
    leer_stream: Callable[[], dict[str, Any]],
    repositorio: RepositorioDeTransaccionesDynamoDB,
    tabla_datos: Table,
    logs: io.StringIO,
    capsys: pytest.CaptureFixture[str],
) -> None:
    importe_raro = 987654
    repositorio.crear(
        USUARIO,
        Transaccion.registrar(
            ID, datos(importe_centimos=importe_raro, nota="Cena con Ana"), INICIO
        ),
    )
    # Y un ítem corrupto, para que también se escriba el aviso del fallo parcial.
    tabla_datos.put_item(
        Item={
            "PK": f"USER#{USUARIO}",
            "SK": "TX#2026-12-03#roto",
            "tipoEntidad": "Transaccion",
            "schemaVersion": 1,
            "nota": "Secreto de Ana",
        }
    )

    invocar(leer_stream())

    salida = logs.getvalue() + capsys.readouterr().out
    # El test mira donde aparecerían los datos: los dos mensajes están.
    assert "Lote publicado en parte" in salida
    assert "ItemDeTransaccionCorrupto" in salida
    for dato in (str(importe_raro), "Ana", USUARIO, "RESTAURANTES", "viaje"):
        assert dato not in salida
