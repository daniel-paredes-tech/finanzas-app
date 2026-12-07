"""Adaptador: el índice `TAG#` en `finanzas-datos` (ADR 0017, decisión 4).

Las mismas condiciones que las copias:
- entrada: `attribute_not_exists(PK) OR versionTx < :v`
- lápida: `attribute_not_exists(PK) OR versionTx <= :v`
Si la condición falla, el evento es repetido o atrasado: nada que hacer.

Solo toca ítems `TAG#` (lo comprueba un test de integración).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from contextos.informes.aplicacion.repositorio_indice_etiquetas import EntradaDeEtiqueta
from contextos.informes.dominio.movimiento import Movimiento
from contextos.informes.infraestructura.item_indice_etiqueta import (
    a_item,
    a_lapida,
    desde_item,
    pk,
    prefijo_sk,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

_CONDICION_FALLIDA = "ConditionalCheckFailedException"
_MAS_NUEVA = "attribute_not_exists(PK) OR versionTx < :v"
_IGUAL_O_MAS_NUEVA = "attribute_not_exists(PK) OR versionTx <= :v"


class RepositorioDeIndiceDeEtiquetasDynamoDB:
    def __init__(self, cliente: DynamoDBClient, nombre_tabla: str) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._serializador = TypeSerializer()
        self._deserializador = TypeDeserializer()

    def indexar(
        self, usuario_id: str, etiqueta: str, movimiento: Movimiento, ahora: datetime
    ) -> None:
        self._escribir_si(
            a_item(usuario_id, etiqueta, movimiento, ahora), _MAS_NUEVA, movimiento.version
        )

    def desindexar(
        self,
        usuario_id: str,
        etiqueta: str,
        movimiento: Movimiento,
        version: int,
        ahora: datetime,
        expira_en: datetime,
    ) -> None:
        self._escribir_si(
            a_lapida(usuario_id, etiqueta, movimiento, version, ahora, expira_en),
            _IGUAL_O_MAS_NUEVA,
            version,
        )

    def con_etiqueta(self, usuario_id: str, etiqueta: str) -> list[EntradaDeEtiqueta]:
        entradas: list[EntradaDeEtiqueta] = []
        argumentos: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            "ExpressionAttributeValues": {
                ":pk": {"S": pk(usuario_id)},
                ":prefijo": {"S": prefijo_sk(etiqueta)},
            },
        }
        while True:
            respuesta = self._cliente.query(**argumentos)
            for crudo in respuesta.get("Items", []):
                entrada = desde_item(
                    {k: self._deserializador.deserialize(v) for k, v in crudo.items()}
                )
                if entrada is not None:
                    entradas.append(entrada)
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                return entradas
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
