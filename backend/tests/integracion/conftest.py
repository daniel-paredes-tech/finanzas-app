"""Fixtures de integración: DynamoDB simulado con moto, sin tocar nunca la cuenta real."""

from collections.abc import Iterator

import boto3
import pytest
from moto import mock_aws
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

REGION = "eu-south-2"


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
