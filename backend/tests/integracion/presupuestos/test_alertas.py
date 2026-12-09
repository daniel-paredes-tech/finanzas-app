"""Tests del handler `finanzas-alertas-presupuesto` con moto: DynamoDB, SNS y una cola SQS
suscrita al tema con el filtro de la persona (como su email).

El mes del resumen es 2099-12 para no depender de la fecha real (un mes pasado no se avisa).
"""

import json
from collections.abc import Callable
from typing import Any

import boto3
import pytest
from mypy_boto3_dynamodb.service_resource import Table

from contextos.presupuestos.entrada import alertas
from contextos.presupuestos.entrada.eventos_de_resumen import EventoNoValido
from tests.integracion.conftest import REGION
from tests.integracion.eventos_http import USUARIO
from tests.integracion.presupuestos.conftest import ContextoFalso, Llamar

MES = "2099-12"
LeerCola = Callable[[], list[dict[str, Any]]]


@pytest.fixture
def cola_del_usuario(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> LeerCola:
    sns = boto3.client("sns", region_name=REGION)
    sqs = boto3.client("sqs", region_name=REGION)
    arn_tema = sns.create_topic(Name="finanzas-avisos-test")["TopicArn"]
    url = sqs.create_queue(QueueName="email-del-usuario")["QueueUrl"]
    arn_cola = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["QueueArn"])["Attributes"][
        "QueueArn"
    ]
    sns.subscribe(
        TopicArn=arn_tema,
        Protocol="sqs",
        Endpoint=arn_cola,
        Attributes={"FilterPolicy": json.dumps({"usuarioId": [USUARIO]})},
    )
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("ARN_TEMA_AVISOS", arn_tema)
    alertas._caso_de_uso.cache_clear()

    def leer() -> list[dict[str, Any]]:
        mensajes = sqs.receive_message(QueueUrl=url, MaxNumberOfMessages=10).get("Messages", [])
        for mensaje in mensajes:
            sqs.delete_message(QueueUrl=url, ReceiptHandle=mensaje["ReceiptHandle"])
        return [json.loads(m["Body"]) for m in mensajes]

    return leer


def resumen_recalculado(gastos: dict[str, int], mes: str = MES) -> dict[str, Any]:
    return {
        "id": "evento-1",
        "source": "finanzas.informes",
        "detail-type": "ResumenMensualRecalculado",
        "detail": {
            "version": 1,
            "idEvento": "e-1",
            "ocurridoEn": "2026-12-08T10:00:00Z",
            "correlationId": "c-1",
            "usuarioId": USUARIO,
            "resumen": {"mes": mes, "porCategoria": gastos},
        },
    }


def crear_presupuesto(llamar: Llamar, categoria: str, limite: int) -> None:
    respuesta = llamar(
        "PUT",
        f"/v1/presupuestos/{categoria}",
        cuerpo={"limiteMensualCentimos": limite},
        cabeceras={"If-None-Match": "*"},
    )
    assert respuesta.status == 201


def test_superar_un_presupuesto_envia_un_unico_email(
    llamar: Llamar, cola_del_usuario: LeerCola
) -> None:
    crear_presupuesto(llamar, "OCIO", 20000)

    alertas.handler(resumen_recalculado({"OCIO": 20001}), ContextoFalso())
    alertas.handler(resumen_recalculado({"OCIO": 20001}), ContextoFalso())  # evento repetido
    alertas.handler(resumen_recalculado({"OCIO": 50000}), ContextoFalso())  # otro gasto

    recibidos = cola_del_usuario()
    assert [m["Subject"] for m in recibidos] == ["Presupuesto superado: Ocio"]


def test_sin_superar_no_envia_nada(llamar: Llamar, cola_del_usuario: LeerCola) -> None:
    crear_presupuesto(llamar, "OCIO", 20000)

    alertas.handler(resumen_recalculado({"OCIO": 20000, "ROPA": 99999}), ContextoFalso())

    assert cola_del_usuario() == []


def test_un_mes_pasado_no_envia_nada(llamar: Llamar, cola_del_usuario: LeerCola) -> None:
    crear_presupuesto(llamar, "OCIO", 20000)

    alertas.handler(resumen_recalculado({"OCIO": 99999}, mes="2020-01"), ContextoFalso())

    assert cola_del_usuario() == []


def test_un_evento_que_no_cumple_el_contrato_falla(cola_del_usuario: LeerCola) -> None:
    """Sale la excepción: reintentos de Lambda y, al final, la cola de fallidos (ADR 0016)."""
    with pytest.raises(EventoNoValido):
        alertas.handler(resumen_recalculado({"OCIO": -1}), ContextoFalso())
