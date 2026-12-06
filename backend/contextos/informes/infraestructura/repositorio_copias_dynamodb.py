"""Adaptador: las copias `INFTX#` en `finanzas-datos` (ADR 0017).

Escrituras condicionales por `versionTx`: un evento repetido o atrasado no cambia nada.
- copia viva: `attribute_not_exists(PK) OR versionTx < :v`
- lápida: `attribute_not_exists(PK) OR versionTx <= :v` (gana a una alta de la misma versión)
Si la condición falla no es un error: es justo lo que la condición quiere evitar.

Solo toca ítems `INFTX#` (lo comprueba un test de integración).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from compartido.mes import Mes
from contextos.informes.dominio.movimiento import Movimiento
from contextos.informes.infraestructura.item_copia import (
    a_item,
    a_lapida,
    desde_item,
    pk,
    prefijo_sk_del_mes,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

_CONDICION_FALLIDA = "ConditionalCheckFailedException"
_MAS_NUEVA = "attribute_not_exists(PK) OR versionTx < :v"
_IGUAL_O_MAS_NUEVA = "attribute_not_exists(PK) OR versionTx <= :v"


class RepositorioDeCopiasDynamoDB:
    def __init__(
        self, cliente: DynamoDBClient, nombre_tabla: str, tamano_pagina: int | None = None
    ) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._tamano_pagina = tamano_pagina
        self._serializador = TypeSerializer()
        self._deserializador = TypeDeserializer()

    def guardar(self, usuario_id: str, movimiento: Movimiento, ahora: datetime) -> None:
        self._escribir_si(a_item(usuario_id, movimiento, ahora), _MAS_NUEVA, movimiento.version)

    def marcar_eliminado(
        self, usuario_id: str, movimiento: Movimiento, ahora: datetime, expira_en: datetime
    ) -> None:
        self._escribir_si(
            a_lapida(usuario_id, movimiento, ahora, expira_en),
            _IGUAL_O_MAS_NUEVA,
            movimiento.version,
        )

    def movimientos_del_mes(self, usuario_id: str, mes: Mes) -> list[Movimiento]:
        movimientos: list[Movimiento] = []
        argumentos: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            "ExpressionAttributeValues": {
                ":pk": {"S": pk(usuario_id)},
                ":prefijo": {"S": prefijo_sk_del_mes(mes)},
            },
            # El recálculo tiene que ver la copia que acaba de escribir este mismo evento.
            "ConsistentRead": True,
        }
        if self._tamano_pagina is not None:
            argumentos["Limit"] = self._tamano_pagina
        while True:
            respuesta = self._cliente.query(**argumentos)
            for crudo in respuesta.get("Items", []):
                item = {k: self._deserializador.deserialize(v) for k, v in crudo.items()}
                movimiento = desde_item(item)
                if movimiento is not None:
                    movimientos.append(movimiento)
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                return movimientos
            argumentos["ExclusiveStartKey"] = siguiente

    def _escribir_si(self, item: dict[str, Any], condicion: str, version: int) -> None:
        try:
            self._cliente.put_item(
                TableName=self._tabla,
                Item={k: self._serializador.serialize(v) for k, v in item.items()},
                ConditionExpression=condicion,
                ExpressionAttributeValues={":v": {"N": str(version)}},
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") != _CONDICION_FALLIDA:
                raise
            # Repetido o atrasado: hay algo igual o más nuevo. Nada que hacer.
