"""Marcas de aviso en DynamoDB y notificador SNS con *filter policy* (moto).

El notificador se prueba suscribiendo dos colas SQS al tema, cada una con el filtro de una
persona: el aviso solo debe llegar a la suya (decisión D1).
"""

import json
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import boto3
import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from compartido.mes import Mes
from contextos.presupuestos.dominio.aviso import AvisoDePresupuesto
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.infraestructura.marcas_dynamodb import MarcasDeAvisoDynamoDB
from contextos.presupuestos.infraestructura.notificador_sns import NotificadorSNS
from tests.integracion.conftest import REGION
from tests.unit.presupuestos.dobles import DICIEMBRE, OTRO_USUARIO, USUARIO, RelojFalso

TABLA = "finanzas-datos-test"
OCIO = CategoriaGasto.OCIO
AVISO = AvisoDePresupuesto(CategoriaGasto.ALIMENTACION, DICIEMBRE, 20000, 123456)

LeerCola = Callable[[], list[dict[str, object]]]


# --- Marcas -----------------------------------------------------------------------------


def test_marcar_solo_la_primera_vez(cliente_dynamodb: DynamoDBClient) -> None:
    marcas = MarcasDeAvisoDynamoDB(cliente_dynamodb, TABLA, RelojFalso())

    assert marcas.marcar(USUARIO, OCIO, DICIEMBRE) is True
    assert marcas.marcar(USUARIO, OCIO, DICIEMBRE) is False
    assert marcas.marcar(USUARIO, OCIO, Mes(2027, 1)) is True
    assert marcas.marcar(USUARIO, CategoriaGasto.ROPA, DICIEMBRE) is True
    assert marcas.marcar(OTRO_USUARIO, OCIO, DICIEMBRE) is True


def test_desmarcar_permite_volver_a_marcar(cliente_dynamodb: DynamoDBClient) -> None:
    marcas = MarcasDeAvisoDynamoDB(cliente_dynamodb, TABLA, RelojFalso())
    marcas.marcar(USUARIO, OCIO, DICIEMBRE)

    marcas.desmarcar(USUARIO, OCIO, DICIEMBRE)
    marcas.desmarcar(USUARIO, OCIO, DICIEMBRE)  # idempotente

    assert marcas.marcar(USUARIO, OCIO, DICIEMBRE) is True


def test_formato_de_la_marca(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> None:
    MarcasDeAvisoDynamoDB(cliente_dynamodb, TABLA, RelojFalso()).marcar(USUARIO, OCIO, DICIEMBRE)

    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": "AVISOPRES#OCIO#2026-12"})[
        "Item"
    ]

    assert item == {
        "PK": f"USER#{USUARIO}",
        "SK": "AVISOPRES#OCIO#2026-12",
        "tipoEntidad": "MarcaDeAviso",
        "schemaVersion": 1,
        "creadoEn": "2026-12-08T10:00:00Z",
        "actualizadoEn": "2026-12-08T10:00:00Z",
        # TTL: el 01/02/2027 (UTC), cuando diciembre ya no se puede avisar.
        "expiraEn": int(datetime(2027, 2, 1, tzinfo=UTC).timestamp()),
    }


# --- Notificador SNS ---------------------------------------------------------------------


@pytest.fixture
def tema_con_dos_personas(tabla_datos: Table) -> Iterator[tuple[str, LeerCola, LeerCola]]:
    """El tema y una cola SQS por persona, cada una con su filter policy (como el email)."""
    sns = boto3.client("sns", region_name=REGION)
    sqs = boto3.client("sqs", region_name=REGION)
    arn_tema = sns.create_topic(Name="finanzas-avisos-test")["TopicArn"]

    def suscribir(usuario: str) -> LeerCola:
        url = sqs.create_queue(QueueName=f"cola-{usuario[:8]}")["QueueUrl"]
        arn = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"][
            "QueueArn"
        ]
        sns.subscribe(
            TopicArn=arn_tema,
            Protocol="sqs",
            Endpoint=arn,
            Attributes={"FilterPolicy": json.dumps({"usuarioId": [usuario]})},
        )

        def leer() -> list[dict[str, object]]:
            mensajes = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10).get("Messages", [])
            return [json.loads(m["Body"]) for m in mensajes]

        return leer

    yield arn_tema, suscribir(USUARIO), suscribir(OTRO_USUARIO)


def test_el_aviso_solo_llega_a_su_persona(
    tema_con_dos_personas: tuple[str, LeerCola, LeerCola],
) -> None:
    arn_tema, cola_usuario, cola_otro = tema_con_dos_personas

    NotificadorSNS(boto3.client("sns", region_name=REGION), arn_tema).enviar(USUARIO, AVISO)

    recibidos = cola_usuario()
    assert len(recibidos) == 1
    assert recibidos[0]["Subject"] == "Presupuesto superado: Alimentacion"
    mensaje = str(recibidos[0]["Message"])
    assert "Alimentación de diciembre de 2026" in mensaje
    assert "Límite: 200,00 €" in mensaje
    assert "Gastado: 1.234,56 € (1.034,56 € de más)" in mensaje
    assert cola_otro() == []
