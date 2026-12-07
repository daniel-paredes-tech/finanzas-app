"""Adaptador DynamoDB del puerto `ContadorDeCupo` (ADR 0019).

Un ítem por persona y día en `finanzas-idempotencia` (la tabla técnica con TTL), con un
atributo por tipo de petición (`escrituras`, `lecturas`) y `expiration` (el atributo de TTL de
la tabla, el mismo que usa Powertools).

Una sola escritura atómica y condicional, sin leer antes: `ADD <tipo> :uno` solo si el contador
no existe o aún está por debajo del límite. Si la condición falla, no se suma nada.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

from compartido.cupo import TipoDePeticion

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

_CONDICION_FALLIDA = "ConditionalCheckFailedException"


class ContadorDeCupoDynamoDB:
    def __init__(self, cliente: DynamoDBClient, tabla: str) -> None:
        self._cliente = cliente
        self._tabla = tabla

    def consumir(self, clave: str, tipo: TipoDePeticion, limite: int, expira_en: int) -> bool:
        try:
            self._cliente.update_item(
                TableName=self._tabla,
                Key={"id": {"S": clave}},
                UpdateExpression="ADD #contador :uno SET #caduca = :caduca",
                ConditionExpression="attribute_not_exists(#contador) OR #contador < :limite",
                ExpressionAttributeNames={"#contador": tipo.value, "#caduca": "expiration"},
                ExpressionAttributeValues={
                    ":uno": {"N": "1"},
                    ":limite": {"N": str(limite)},
                    ":caduca": {"N": str(expira_en)},
                },
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == _CONDICION_FALLIDA:
                return False
            raise
        return True
