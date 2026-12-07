"""Tests del adaptador DynamoDB del cupo diario (ADR 0019) contra `finanzas-idempotencia` en moto.

El contador es un `UpdateItem` con `ADD <tipo> :uno` y la condición
`attribute_not_exists(<tipo>) OR <tipo> < :limite`: atómico, sin leer antes.
"""

from typing import Any

import boto3
import pytest
from botocore.exceptions import ClientError
from mypy_boto3_dynamodb.service_resource import Table

from compartido.cupo import TipoDePeticion
from plataforma.cupo.infraestructura.contador_dynamodb import ContadorDeCupoDynamoDB

REGION = "eu-south-2"
CLAVE = "cupo#0b5c9a2e-1111-4222-8333-444455556666#2026-12-07"
EXPIRA_EN = 1_796_774_400


@pytest.fixture
def contador(tabla_idempotencia: Table) -> ContadorDeCupoDynamoDB:
    return ContadorDeCupoDynamoDB(
        boto3.client("dynamodb", region_name=REGION), tabla_idempotencia.name
    )


def _item(tabla: Table) -> dict[str, Any]:
    return tabla.get_item(Key={"id": CLAVE}, ConsistentRead=True).get("Item", {})


def test_la_primera_peticion_crea_el_contador_con_su_caducidad(
    contador: ContadorDeCupoDynamoDB, tabla_idempotencia: Table
) -> None:
    assert contador.consumir(CLAVE, TipoDePeticion.ESCRITURA, 300, EXPIRA_EN) is True

    assert _item(tabla_idempotencia) == {
        "id": CLAVE,
        "escrituras": 1,
        "expiration": EXPIRA_EN,
    }


def test_suma_hasta_el_limite_y_despues_rechaza_sin_sumar(
    contador: ContadorDeCupoDynamoDB, tabla_idempotencia: Table
) -> None:
    resultados = [
        contador.consumir(CLAVE, TipoDePeticion.ESCRITURA, 3, EXPIRA_EN) for _ in range(5)
    ]

    assert resultados == [True, True, True, False, False]
    assert _item(tabla_idempotencia)["escrituras"] == 3


def test_lecturas_y_escrituras_son_contadores_distintos_del_mismo_item(
    contador: ContadorDeCupoDynamoDB, tabla_idempotencia: Table
) -> None:
    contador.consumir(CLAVE, TipoDePeticion.ESCRITURA, 1, EXPIRA_EN)
    assert contador.consumir(CLAVE, TipoDePeticion.ESCRITURA, 1, EXPIRA_EN) is False

    assert contador.consumir(CLAVE, TipoDePeticion.LECTURA, 1, EXPIRA_EN) is True
    item = _item(tabla_idempotencia)
    assert (item["escrituras"], item["lecturas"]) == (1, 1)


def test_si_el_limite_baja_por_debajo_de_lo_gastado_se_rechaza(
    contador: ContadorDeCupoDynamoDB,
) -> None:
    for _ in range(5):
        contador.consumir(CLAVE, TipoDePeticion.LECTURA, 10, EXPIRA_EN)

    assert contador.consumir(CLAVE, TipoDePeticion.LECTURA, 3, EXPIRA_EN) is False


def test_cada_clave_tiene_su_propio_contador(
    contador: ContadorDeCupoDynamoDB, tabla_idempotencia: Table
) -> None:
    otra_clave = "cupo#0b5c9a2e-1111-4222-8333-444455556666#2026-12-08"
    contador.consumir(CLAVE, TipoDePeticion.ESCRITURA, 1, EXPIRA_EN)

    assert contador.consumir(otra_clave, TipoDePeticion.ESCRITURA, 1, EXPIRA_EN + 86_400) is True
    assert tabla_idempotencia.get_item(Key={"id": otra_clave})["Item"]["expiration"] == (
        EXPIRA_EN + 86_400
    )


def test_otros_errores_de_dynamodb_no_se_toman_por_cupo_agotado(
    tabla_idempotencia: Table,
) -> None:
    """Si la tabla falla, la petición falla (500): no se deja pasar ni se responde 429."""
    contador = ContadorDeCupoDynamoDB(boto3.client("dynamodb", region_name=REGION), "no-existe")

    with pytest.raises(ClientError):
        contador.consumir(CLAVE, TipoDePeticion.ESCRITURA, 300, EXPIRA_EN)
