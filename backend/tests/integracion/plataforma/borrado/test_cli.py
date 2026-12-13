"""La línea de comandos del borrado (`python -m plataforma.borrado`, que lanza
`scripts/borrar-usuario.sh`), ADR 0027.

Adaptadores reales con moto (DynamoDB, S3, SNS y SQS) y la cuenta en memoria (Cognito no está
en moto sin `joserfc`). Por defecto **simula**; solo borra con `--confirmar` y escribiendo BORRAR.
"""

import json
from dataclasses import dataclass
from datetime import datetime

import boto3
import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from plataforma.borrado.aplicacion.borrar_usuario import BorrarUsuario
from plataforma.borrado.aplicacion.hacer_inventario import HacerInventario
from plataforma.borrado.entrada.cli import (
    ABORTADO,
    ARGUMENTOS_NO_VALIDOS,
    CORRECTO,
    PALABRA_DE_CONFIRMACION,
    ejecutar,
)
from plataforma.borrado.infraestructura.archivos_s3 import ArchivosS3
from plataforma.borrado.infraestructura.colas_sqs import ColasDelProyectoSQS
from plataforma.borrado.infraestructura.datos_dynamodb import DatosDelUsuarioDynamoDB
from plataforma.borrado.infraestructura.suscripciones_sns import SuscripcionesSNS
from tests.integracion.conftest import REGION
from tests.unit.plataforma.borrado.dobles import (
    OTRO_USUARIO,
    USUARIO,
    CuentaEnMemoria,
    EsperaFalsa,
    Registro,
)

TABLA = "finanzas-datos-test"


@dataclass
class Montaje:
    inventario: HacerInventario
    borrar: BorrarUsuario
    cuenta: CuentaEnMemoria
    tabla: Table
    salida: list[str]

    def correr(self, *argumentos: str, respuesta: str = "") -> int:
        return ejecutar(
            list(argumentos),
            self.inventario,
            self.borrar,
            preguntar=lambda _: respuesta,
            escribir=self.salida.append,
            ahora=lambda: datetime(2026, 12, 13, 12, 0),
        )

    def items(self, usuario: str) -> int:
        return len(
            self.tabla.query(
                KeyConditionExpression="PK = :pk",
                ExpressionAttributeValues={":pk": f"USER#{usuario}"},
            )["Items"]
        )


@pytest.fixture
def montaje(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> Montaje:
    for usuario in (USUARIO, OTRO_USUARIO):
        for sk in ("PROFILE", "TX#2026-11-03#a", "SUMMARY#2026-11"):
            tabla_datos.put_item(Item={"PK": f"USER#{usuario}", "SK": sk})
    s3 = boto3.client("s3", region_name=REGION)
    for bucket in ("tickets-test", "importaciones-test"):
        s3.create_bucket(
            Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "eu-south-2"}
        )
        s3.put_object(Bucket=bucket, Key=f"{USUARIO}/a", Body=b"x")
        s3.put_object(Bucket=bucket, Key=f"{OTRO_USUARIO}/b", Body=b"x")
    sns = boto3.client("sns", region_name=REGION)
    sqs = boto3.client("sqs", region_name=REGION)
    arn_tema = sns.create_topic(Name="avisos-test")["TopicArn"]
    url = sqs.create_queue(QueueName="email")["QueueUrl"]
    arn_cola = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"][
        "QueueArn"
    ]
    sns.subscribe(
        TopicArn=arn_tema,
        Protocol="sqs",
        Endpoint=arn_cola,
        Attributes={"FilterPolicy": json.dumps({"usuarioId": [USUARIO]})},
    )

    datos = DatosDelUsuarioDynamoDB(cliente_dynamodb, TABLA)
    archivos = [
        ArchivosS3(s3, "tickets-test", "tickets"),
        ArchivosS3(s3, "importaciones-test", "importaciones"),
    ]
    suscripciones = SuscripcionesSNS(sns, arn_tema)
    cuenta = CuentaEnMemoria(Registro(), {USUARIO, OTRO_USUARIO})
    colas = ColasDelProyectoSQS(sqs)
    return Montaje(
        HacerInventario(datos, archivos, suscripciones, cuenta, colas),
        BorrarUsuario(datos, archivos, suscripciones, cuenta, colas, EsperaFalsa()),
        cuenta,
        tabla_datos,
        [],
    )


def test_por_defecto_simula_y_no_borra_nada(montaje: Montaje) -> None:
    assert montaje.correr(USUARIO) == CORRECTO

    texto = "\n".join(montaje.salida)
    assert "Simulación" in texto and "no se ha borrado nada" in texto
    assert "3 ítems" in texto
    assert montaje.items(USUARIO) == 3
    assert USUARIO in montaje.cuenta.usuarios


def test_simular_explicito_tampoco_borra(montaje: Montaje) -> None:
    assert montaje.correr(USUARIO, "--simular") == CORRECTO
    assert montaje.items(USUARIO) == 3


def test_confirmar_y_escribir_la_palabra_borra_todo(montaje: Montaje) -> None:
    resultado = montaje.correr(USUARIO, "--confirmar", respuesta=PALABRA_DE_CONFIRMACION)

    assert resultado == CORRECTO
    assert montaje.items(USUARIO) == 0
    assert montaje.items(OTRO_USUARIO) == 3
    assert montaje.cuenta.usuarios == {OTRO_USUARIO}
    texto = "\n".join(montaje.salida)
    assert "Borrado terminado" in texto
    # Lo que no se puede borrar por usuario se recuerda siempre (docs/producto.md).
    assert "finanzas-idempotencia" in texto
    # Y cuándo repetir la simulación: al caducar su token (1 h) y sus reintentos (24 h).
    assert "a partir del 13/12/2026 13:00 y del 14/12/2026 12:00" in texto


@pytest.mark.parametrize("respuesta", ["", "borrar", "s", "BORRAR "])
def test_cualquier_otra_respuesta_cancela(montaje: Montaje, respuesta: str) -> None:
    resultado = montaje.correr(USUARIO, "--confirmar", respuesta=respuesta)

    assert resultado == ABORTADO
    assert montaje.items(USUARIO) == 3
    assert USUARIO in montaje.cuenta.usuarios


@pytest.mark.parametrize(
    "argumentos",
    [
        [],
        ["no-es-un-sub"],
        [USUARIO, "--confirmar", "--simular"],
        [USUARIO, OTRO_USUARIO],
        [USUARIO, "--otra"],
    ],
)
def test_argumentos_no_validos(montaje: Montaje, argumentos: list[str]) -> None:
    assert montaje.correr(*argumentos, respuesta=PALABRA_DE_CONFIRMACION) == ARGUMENTOS_NO_VALIDOS
    assert montaje.items(USUARIO) == 3


def test_nada_que_borrar(montaje: Montaje) -> None:
    nadie = "ffffffff-ffff-4fff-8fff-ffffffffffff"

    assert montaje.correr(nadie, "--confirmar", respuesta=PALABRA_DE_CONFIRMACION) == CORRECTO
    assert "No hay nada" in "\n".join(montaje.salida)
