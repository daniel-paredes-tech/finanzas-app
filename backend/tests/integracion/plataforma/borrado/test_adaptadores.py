"""Adaptadores del borrado (ADR 0027): DynamoDB, S3, SNS y SQS con moto; Cognito con el Stubber
de botocore (la parte de Cognito de moto necesita `joserfc`, que no usamos).
"""

import json
from collections.abc import Iterator

import boto3
import pytest
from botocore.stub import Stubber
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from plataforma.borrado.aplicacion.suscripciones import SuscripcionesEncontradas
from plataforma.borrado.infraestructura.archivos_s3 import ArchivosS3
from plataforma.borrado.infraestructura.colas_sqs import ColasDelProyectoSQS
from plataforma.borrado.infraestructura.cuenta_cognito import CuentaCognito
from plataforma.borrado.infraestructura.datos_dynamodb import DatosDelUsuarioDynamoDB
from plataforma.borrado.infraestructura.suscripciones_sns import SuscripcionesSNS
from tests.integracion.conftest import REGION
from tests.unit.plataforma.borrado.dobles import OTRO_USUARIO, USUARIO

TABLA = "finanzas-datos-test"
BUCKET = "finanzas-tickets-test"
POOL = "eu-south-2_PRUEBA"


# --- DynamoDB ---------------------------------------------------------------------------


def poner(tabla: Table, pk: str, sk: str) -> None:
    tabla.put_item(Item={"PK": pk, "SK": sk, "tipoEntidad": "X", "schemaVersion": 1})


def test_lista_solo_los_items_de_la_persona(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table
) -> None:
    poner(tabla_datos, f"USER#{USUARIO}", "PROFILE")
    poner(tabla_datos, f"USER#{USUARIO}", "TX#2026-11-03#a")
    poner(tabla_datos, f"USER#{OTRO_USUARIO}", "PROFILE")
    poner(tabla_datos, "SISTEMA", "MIGRACION#0001")
    poner(tabla_datos, f"EVENTO#consumidor#{USUARIO}", "EVENTO")

    claves = DatosDelUsuarioDynamoDB(cliente_dynamodb, TABLA).claves(USUARIO)

    assert sorted(claves) == ["PROFILE", "TX#2026-11-03#a"]


def test_lista_con_paginas_y_borra_por_lotes(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table
) -> None:
    """60 ítems: varias páginas y más de un lote de 25 (el máximo de BatchWriteItem)."""
    for n in range(60):
        poner(tabla_datos, f"USER#{USUARIO}", f"TX#2026-11-01#{n:03d}")
    poner(tabla_datos, f"USER#{OTRO_USUARIO}", "PROFILE")
    datos = DatosDelUsuarioDynamoDB(cliente_dynamodb, TABLA, tamano_de_pagina=7)

    claves = datos.claves(USUARIO)
    datos.borrar(USUARIO, claves)

    assert len(claves) == 60
    assert datos.claves(USUARIO) == []
    assert datos.claves(OTRO_USUARIO) == ["PROFILE"]


def test_borrar_nada_no_falla(cliente_dynamodb: DynamoDBClient) -> None:
    DatosDelUsuarioDynamoDB(cliente_dynamodb, TABLA).borrar(USUARIO, [])


# --- S3 ---------------------------------------------------------------------------------


@pytest.fixture
def bucket(tabla_datos: Table) -> str:
    s3 = boto3.client("s3", region_name=REGION)
    s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "eu-south-2"})
    for clave in [
        f"{USUARIO}/t1.jpg",
        f"{USUARIO}/t2.jpg",
        f"{USUARIO}/sub/t3.jpg",
        f"{OTRO_USUARIO}/t4.jpg",
        f"{USUARIO}-falso/t5.jpg",  # empieza igual, pero no es su carpeta
        f"otra/{USUARIO}/t6.jpg",
    ]:
        s3.put_object(Bucket=BUCKET, Key=clave, Body=b"x")
    return BUCKET


def test_lista_y_borra_solo_su_carpeta(bucket: str) -> None:
    s3 = boto3.client("s3", region_name=REGION)
    archivos = ArchivosS3(s3, bucket, "tickets", tamano_de_pagina=2)

    claves = archivos.claves(USUARIO)
    archivos.borrar(claves)

    assert sorted(claves) == [f"{USUARIO}/sub/t3.jpg", f"{USUARIO}/t1.jpg", f"{USUARIO}/t2.jpg"]
    assert archivos.claves(USUARIO) == []
    quedan = sorted(o["Key"] for o in s3.list_objects_v2(Bucket=bucket)["Contents"])
    assert quedan == sorted(
        [f"{OTRO_USUARIO}/t4.jpg", f"{USUARIO}-falso/t5.jpg", f"otra/{USUARIO}/t6.jpg"]
    )
    assert archivos.nombre == "tickets"


def test_borrar_ninguna_clave_no_llama_a_s3(bucket: str) -> None:
    ArchivosS3(boto3.client("s3", region_name=REGION), bucket, "tickets").borrar([])


# --- SNS --------------------------------------------------------------------------------


@pytest.fixture
def tema(tabla_datos: Table) -> str:
    sns = boto3.client("sns", region_name=REGION)
    sqs = boto3.client("sqs", region_name=REGION)
    arn_tema = sns.create_topic(Name="finanzas-avisos-test")["TopicArn"]

    def suscribir(nombre: str, filtro: dict[str, list[object]] | None) -> None:
        url = sqs.create_queue(QueueName=nombre)["QueueUrl"]
        arn = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"][
            "QueueArn"
        ]
        atributos = {} if filtro is None else {"FilterPolicy": json.dumps(filtro)}
        sns.subscribe(TopicArn=arn_tema, Protocol="sqs", Endpoint=arn, Attributes=atributos)

    suscribir("email-usuario", {"usuarioId": [USUARIO]})
    suscribir("email-otro", {"usuarioId": [OTRO_USUARIO]})
    # La del propietario ampliada para una prueba (ADR 0022): no es solo de esta persona.
    suscribir("email-compartido", {"usuarioId": [OTRO_USUARIO, USUARIO]})
    suscribir("email-sin-filtro", None)
    # Revisión de seguridad R1: no es una lista de textos, y dejaría pasar los avisos de todos.
    suscribir("email-no-estandar", {"usuarioId": [{"exists": True}]})
    return arn_tema


def test_encuentra_solo_su_suscripcion_y_avisa_del_resto(tema: str) -> None:
    sns = boto3.client("sns", region_name=REGION)
    suscripciones = SuscripcionesSNS(sns, tema)

    encontradas = suscripciones.buscar(USUARIO)

    assert len(encontradas.propias) == 1
    assert encontradas.compartidas == 1
    assert encontradas.sin_filtro == 1
    assert encontradas.no_estandar == 1
    [arn] = encontradas.propias
    assert arn.startswith(tema)


def test_dar_de_baja(tema: str) -> None:
    sns = boto3.client("sns", region_name=REGION)
    suscripciones = SuscripcionesSNS(sns, tema)
    [arn] = suscripciones.buscar(USUARIO).propias

    suscripciones.dar_de_baja(arn)

    assert suscripciones.buscar(USUARIO).propias == ()
    assert len(suscripciones.buscar(OTRO_USUARIO).propias) == 1


def test_sin_suscripciones(tabla_datos: Table) -> None:
    sns = boto3.client("sns", region_name=REGION)
    arn_tema = sns.create_topic(Name="vacio")["TopicArn"]

    assert SuscripcionesSNS(sns, arn_tema).buscar(USUARIO) == SuscripcionesEncontradas((), 0, 0, 0)


# --- SQS --------------------------------------------------------------------------------


def test_colas_del_proyecto_con_mensajes(tabla_datos: Table) -> None:
    sqs = boto3.client("sqs", region_name=REGION)
    for nombre, mensajes in [
        ("finanzas-tickets-fallidos", 2),
        ("finanzas-publicador-fallidos", 0),
        ("finanzas-tickets-subidos", 5),  # de trabajo: también avisa (revisión, B1)
        ("otra-cosa-fallidos", 1),  # no es del proyecto
    ]:
        url = sqs.create_queue(QueueName=nombre)["QueueUrl"]
        for n in range(mensajes):
            sqs.send_message(QueueUrl=url, MessageBody=str(n))

    assert ColasDelProyectoSQS(sqs).con_mensajes() == {
        "finanzas-tickets-fallidos": 2,
        "finanzas-tickets-subidos": 5,
    }


# --- Cognito (Stubber) ------------------------------------------------------------------


@pytest.fixture
def cognito() -> Iterator[tuple[CuentaCognito, Stubber]]:
    cliente = boto3.client("cognito-idp", region_name=REGION)
    with Stubber(cliente) as stubber:
        yield CuentaCognito(cliente, POOL), stubber
        stubber.assert_no_pending_responses()


def encontrar(stubber: Stubber, nombre: str | None) -> None:
    usuarios = [] if nombre is None else [{"Username": nombre, "Attributes": []}]
    stubber.add_response(
        "list_users",
        {"Users": usuarios},
        {"UserPoolId": POOL, "Filter": f'sub = "{USUARIO}"', "Limit": 1},
    )


def test_existe(cognito: tuple[CuentaCognito, Stubber]) -> None:
    cuenta, stubber = cognito
    encontrar(stubber, "nombre-interno")
    encontrar(stubber, None)

    assert cuenta.existe(USUARIO) is True
    assert cuenta.existe(USUARIO) is False


def test_desactivar_cierra_tambien_las_sesiones(cognito: tuple[CuentaCognito, Stubber]) -> None:
    cuenta, stubber = cognito
    encontrar(stubber, "nombre-interno")
    stubber.add_response(
        "admin_disable_user", {}, {"UserPoolId": POOL, "Username": "nombre-interno"}
    )
    stubber.add_response(
        "admin_user_global_sign_out", {}, {"UserPoolId": POOL, "Username": "nombre-interno"}
    )

    cuenta.desactivar(USUARIO)


def test_borrar(cognito: tuple[CuentaCognito, Stubber]) -> None:
    cuenta, stubber = cognito
    encontrar(stubber, "nombre-interno")
    stubber.add_response(
        "admin_delete_user", {}, {"UserPoolId": POOL, "Username": "nombre-interno"}
    )

    cuenta.borrar(USUARIO)


def test_desactivar_o_borrar_a_alguien_que_no_esta_no_hace_nada(
    cognito: tuple[CuentaCognito, Stubber],
) -> None:
    cuenta, stubber = cognito
    encontrar(stubber, None)
    encontrar(stubber, None)

    cuenta.desactivar(USUARIO)
    cuenta.borrar(USUARIO)
