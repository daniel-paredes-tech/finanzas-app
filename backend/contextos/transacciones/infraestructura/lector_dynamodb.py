"""Adaptador: leer todas las transacciones de una persona por páginas (mejora 05, exportar).

Una `Query` de `PK = USER#<sub>` y `SK` que empieza por `TX#`, con `Limit` y el cursor de
DynamoDB (`LastEvaluatedKey`). Solo lectura: el rol de `finanzas-transacciones-portabilidad`
solo tiene `dynamodb:Query`.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer

from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.item_transaccion import CADENA, desde_item, pk

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

PREFIJO_SK = "TX#"


class LectorDeTransaccionesDynamoDB:
    def __init__(self, cliente: DynamoDBClient, nombre_tabla: str) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._deserializador = TypeDeserializer()

    def pagina(
        self, usuario_id: str, *, limite: int, despues_de: Any
    ) -> tuple[list[Transaccion], Any]:
        consulta: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            "ExpressionAttributeValues": {
                ":pk": {"S": pk(usuario_id)},
                ":prefijo": {"S": PREFIJO_SK},
            },
            "Limit": limite,
        }
        if despues_de is not None:
            consulta["ExclusiveStartKey"] = despues_de
        respuesta = self._cliente.query(**consulta)
        transacciones = [
            desde_item({k: self._deserializador.deserialize(v) for k, v in item.items()}, CADENA)
            for item in respuesta.get("Items", [])
        ]
        return transacciones, respuesta.get("LastEvaluatedKey") or None
