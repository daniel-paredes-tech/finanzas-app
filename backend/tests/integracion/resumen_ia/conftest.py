"""Fixtures de integración de resumen-ia (ADR 0026): el tema SNS con una cola SQS por persona,
cada una con su *filter policy* (como su email), y lo mínimo de LambdaContext."""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import boto3
import pytest
from mypy_boto3_dynamodb.service_resource import Table

# Antes de importar los handlers: Tracer y Metrics leen su configuración al crearse.
os.environ["POWERTOOLS_TRACE_DISABLED"] = "true"
os.environ["POWERTOOLS_METRICS_NAMESPACE"] = "finanzas-test"

from tests.integracion.conftest import REGION  # noqa: E402
from tests.unit.resumen_ia.dobles import OTRO_USUARIO, USUARIO  # noqa: E402

LeerCola = Callable[[], list[dict[str, Any]]]


@dataclass(frozen=True)
class Tema:
    arn: str
    cola_usuario: LeerCola
    cola_otro: LeerCola


@pytest.fixture
def tema(tabla_datos: Table) -> Tema:
    """Depende de `tabla_datos` para vivir dentro del mismo `mock_aws`."""
    sns = boto3.client("sns", region_name=REGION)
    sqs = boto3.client("sqs", region_name=REGION)
    arn_tema = sns.create_topic(Name="finanzas-avisos-test")["TopicArn"]

    def suscribir(usuario: str) -> LeerCola:
        url = sqs.create_queue(QueueName=f"email-{usuario[:8]}")["QueueUrl"]
        arn = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"][
            "QueueArn"
        ]
        sns.subscribe(
            TopicArn=arn_tema,
            Protocol="sqs",
            Endpoint=arn,
            Attributes={"FilterPolicy": json.dumps({"usuarioId": [usuario]})},
        )

        def leer() -> list[dict[str, Any]]:
            mensajes = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10).get("Messages", [])
            for mensaje in mensajes:
                sqs.delete_message(QueueUrl=url, ReceiptHandle=mensaje["ReceiptHandle"])
            return [json.loads(m["Body"]) for m in mensajes]

        return leer

    return Tema(arn_tema, suscribir(USUARIO), suscribir(OTRO_USUARIO))


@dataclass
class ContextoFalso:
    """Lo mínimo de LambdaContext que usa el Logger."""

    function_name: str = "finanzas-resumen-ia"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-resumen-ia"
    )
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000
