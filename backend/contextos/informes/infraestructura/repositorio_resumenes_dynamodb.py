"""Adaptador: los resúmenes `SUMMARY#` en `finanzas-datos`, con bloqueo optimista (ADR 0017).

Como en transacciones (ADR 0009), si botocore reintenta un `PutItem` cuya respuesta se perdió,
el reintento choca con su propia condición. Con `ALL_OLD`, si lo guardado es exactamente lo
que se quería escribir, es nuestra escritura y no un conflicto.

Solo toca ítems `SUMMARY#`.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from compartido.mes import Mes
from contextos.informes.aplicacion.repositorio_resumenes import ResumenCambiado, ResumenGuardado
from contextos.informes.infraestructura.item_resumen import a_item, desde_item, pk, sk

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

_CONDICION_FALLIDA = "ConditionalCheckFailedException"


class RepositorioDeResumenesDynamoDB:
    def __init__(
        self,
        cliente: DynamoDBClient,
        nombre_tabla: str,
        correlacion: Callable[[], str | None] = lambda: None,
    ) -> None:
        """`correlacion`: el `correlationId` del evento en curso (el handler le pasa
        `logger.get_correlation_id`). Se guarda en el resumen para el publicador."""
        self._cliente = cliente
        self._correlacion = correlacion
        self._tabla = nombre_tabla
        self._serializador = TypeSerializer()
        self._deserializador = TypeDeserializer()

    def obtener(self, usuario_id: str, mes: Mes) -> ResumenGuardado | None:
        respuesta = self._cliente.get_item(
            TableName=self._tabla,
            Key={"PK": {"S": pk(usuario_id)}, "SK": {"S": sk(mes)}},
            ConsistentRead=True,
        )
        crudo = respuesta.get("Item")
        return None if crudo is None else desde_item(self._deserializar(crudo))

    def guardar(
        self, usuario_id: str, guardado: ResumenGuardado, version_esperada: int | None
    ) -> None:
        item = a_item(usuario_id, guardado, self._correlacion())
        argumentos: dict[str, Any] = {
            "TableName": self._tabla,
            "Item": {k: self._serializador.serialize(v) for k, v in item.items()},
            "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
        }
        if version_esperada is None:
            argumentos["ConditionExpression"] = "attribute_not_exists(PK)"
        else:
            argumentos["ConditionExpression"] = "#v = :esperada"
            argumentos["ExpressionAttributeNames"] = {"#v": "version"}
            argumentos["ExpressionAttributeValues"] = {":esperada": {"N": str(version_esperada)}}
        try:
            self._cliente.put_item(**argumentos)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") != _CONDICION_FALLIDA:
                raise
            anterior = error.response.get("Item")
            if isinstance(anterior, dict) and self._deserializar(anterior) == item:
                return  # reintento de botocore de una escritura que ya se aplicó
            raise ResumenCambiado() from None

    def listar(self, usuario_id: str, desde: Mes, hasta: Mes) -> list[ResumenGuardado]:
        guardados: list[ResumenGuardado] = []
        argumentos: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND SK BETWEEN :desde AND :hasta",
            "ExpressionAttributeValues": {
                ":pk": {"S": pk(usuario_id)},
                ":desde": {"S": sk(desde)},
                ":hasta": {"S": sk(hasta)},
            },
        }
        while True:
            respuesta = self._cliente.query(**argumentos)
            guardados += [desde_item(self._deserializar(i)) for i in respuesta.get("Items", [])]
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                return guardados
            argumentos["ExclusiveStartKey"] = siguiente

    def _deserializar(self, crudo: Any) -> dict[str, Any]:
        return {k: self._deserializador.deserialize(v) for k, v in crudo.items()}
