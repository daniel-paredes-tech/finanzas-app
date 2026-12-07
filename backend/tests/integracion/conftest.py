"""Fixtures de integración: DynamoDB, EventBridge y SQS simulados con moto, sin tocar nunca la
cuenta real."""

import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from typing import Any

import boto3
import pytest
from moto import mock_aws
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_events.client import EventBridgeClient

REGION = "eu-south-2"
BUS = "finanzas-eventos-test"

LeerPublicados = Callable[[], list[dict[str, Any]]]
LeerStream = Callable[[], dict[str, Any]]


@pytest.fixture(autouse=True)
def credenciales_falsas(monkeypatch: pytest.MonkeyPatch) -> None:
    """Sin perfil real y con credenciales falsas: si moto no interceptara una llamada,
    fallaría por credenciales en lugar de llegar a la cuenta de AWS."""
    for variable in ("AWS_PROFILE", "AWS_DEFAULT_PROFILE"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", REGION)


@pytest.fixture
def tabla_datos() -> Iterator[Table]:
    """`finanzas-datos` con el mismo esquema que en AWS (docs/modelo-datos.md)."""
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name=REGION)
        tabla = dynamodb.create_table(
            TableName="finanzas-datos-test",
            KeySchema=[
                {"AttributeName": "PK", "KeyType": "HASH"},
                {"AttributeName": "SK", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "PK", "AttributeType": "S"},
                {"AttributeName": "SK", "AttributeType": "S"},
                {"AttributeName": "GSI1PK", "AttributeType": "S"},
                {"AttributeName": "GSI1SK", "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": "GSI1",
                    "KeySchema": [
                        {"AttributeName": "GSI1PK", "KeyType": "HASH"},
                        {"AttributeName": "GSI1SK", "KeyType": "RANGE"},
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                }
            ],
            BillingMode="PAY_PER_REQUEST",
            StreamSpecification={"StreamEnabled": True, "StreamViewType": "NEW_AND_OLD_IMAGES"},
        )
        yield tabla


@pytest.fixture
def cliente_dynamodb(tabla_datos: Table) -> DynamoDBClient:
    """Cliente de bajo nivel, dentro del mismo moto que `tabla_datos`."""
    return boto3.client("dynamodb", region_name=REGION)


@pytest.fixture
def tabla_idempotencia(tabla_datos: Table) -> Table:
    """`finanzas-idempotencia` (esquema de Powertools), dentro del mismo moto."""
    dynamodb = boto3.resource("dynamodb", region_name=REGION)
    return dynamodb.create_table(
        TableName="finanzas-idempotencia-test",
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )


@pytest.fixture
def cliente_eventos(tabla_datos: Table) -> EventBridgeClient:
    """El bus de eventos. Depende de `tabla_datos` para vivir dentro del mismo `mock_aws`."""
    eventos = boto3.client("events", region_name=REGION)
    eventos.create_event_bus(Name=BUS)
    return eventos


@pytest.fixture
def leer_publicados(cliente_eventos: EventBridgeClient) -> LeerPublicados:
    """Una cola SQS recibe todo lo que llega al bus con `source` finanzas.*; esto lo lee."""
    sqs = boto3.client("sqs", region_name=REGION)
    url = sqs.create_queue(QueueName="copia-del-bus")["QueueUrl"]
    arn = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"][
        "QueueArn"
    ]
    cliente_eventos.put_rule(
        Name="todo-a-sqs",
        EventBusName=BUS,
        EventPattern=json.dumps({"source": [{"prefix": "finanzas."}]}),
    )
    cliente_eventos.put_targets(
        Rule="todo-a-sqs", EventBusName=BUS, Targets=[{"Id": "sqs", "Arn": arn}]
    )

    def leer() -> list[dict[str, Any]]:
        mensajes: list[dict[str, Any]] = []
        while True:
            respuesta = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10)
            lote = respuesta.get("Messages", [])
            if not lote:
                return mensajes
            for mensaje in lote:
                mensajes.append(json.loads(mensaje["Body"]))
                sqs.delete_message(QueueUrl=url, ReceiptHandle=mensaje["ReceiptHandle"])

    return leer


@pytest.fixture
def leer_stream(tabla_datos: Table) -> LeerStream:
    """Los registros nuevos del stream de la tabla, en el formato del evento que entrega Lambda."""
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
            instante = registro["dynamodb"].get("ApproximateCreationDateTime")
            if not isinstance(instante, datetime):
                instante = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)
            registro["dynamodb"]["ApproximateCreationDateTime"] = instante.timestamp()
            registros.append(registro)
        return {"Records": registros}

    return leer
