"""Fixtures del publicador: bus de EventBridge con una regla que copia todo a una cola SQS, para
leer lo que se publica. Todo en moto (la tabla `tabla_datos` ya tiene Streams activado)."""

import json
import os
from collections.abc import Callable
from typing import Any

import boto3
import pytest
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_events.client import EventBridgeClient

# Antes de importar el handler: Tracer y Metrics leen su configuración al crearse.
os.environ["POWERTOOLS_TRACE_DISABLED"] = "true"
os.environ["POWERTOOLS_METRICS_NAMESPACE"] = "finanzas-test"

REGION = "eu-south-2"
BUS = "finanzas-eventos-test"

LeerPublicados = Callable[[], list[dict[str, Any]]]


@pytest.fixture
def cliente_eventos(tabla_datos: Table) -> EventBridgeClient:
    """Depende de `tabla_datos` para vivir dentro del mismo `mock_aws`."""
    eventos = boto3.client("events", region_name=REGION)
    eventos.create_event_bus(Name=BUS)
    return eventos


@pytest.fixture
def leer_publicados(cliente_eventos: EventBridgeClient) -> LeerPublicados:
    """Una cola SQS recibe todo lo que llega al bus con `source` finanzas.*."""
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
