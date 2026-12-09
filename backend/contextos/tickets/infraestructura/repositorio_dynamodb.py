"""Adaptador: los tickets (`RECEIPT#<id>`) y su cupo diario (`RECEIPTQUOTA#<día>`) sobre la
tabla `finanzas-datos` (ADR 0024).

La misma técnica que recurrentes e importaciones:
- crear con cupo: `TransactWriteItems` con el `Put` condicional (`attribute_not_exists(PK)`) y
  el `Update` del contador (`ADD fotos :uno` si no ha llegado al límite). Las dos o ninguna.
- guardar: `PutItem` del ítem **completo** con `version = :esperada`.
- eliminar: `DeleteItem` con `version = :esperada`.
- 404 frente a 412 con una sola escritura: `ReturnValuesOnConditionCheckFailure=ALL_OLD`.
- Si la condición falla y lo guardado es exactamente lo que se quería escribir, era nuestra
  escritura anterior (un reintento de boto3); no es un conflicto.
- `TransactionConflict` (otra escritura en curso sobre el ítem) → `VersionDistinta`.

Solo toca ítems `RECEIPT#` y `RECEIPTQUOTA#` (su dueño es este contexto, docs/modelo-datos.md).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from compartido.upcasters import CadenaDeUpcasters
from contextos.tickets.dominio.errores import TicketNoEncontrado, TicketYaExiste, VersionDistinta
from contextos.tickets.dominio.ticket import Ticket
from contextos.tickets.infraestructura.item_ticket import (
    CADENA,
    PREFIJO_SK,
    TIPO_CUPO,
    a_item,
    desde_item,
    pk,
    sk,
    sk_cupo,
)

if TYPE_CHECKING:
    # Solo para mypy: boto3-stubs es de desarrollo y no existe en el runtime de Lambda.
    from mypy_boto3_dynamodb.client import DynamoDBClient

_CONDICION_FALLIDA = "ConditionalCheckFailedException"
_CONFLICTO_DE_TRANSACCION = "TransactionConflictException"
_TRANSACCION_CANCELADA = "TransactionCanceledException"
_CONDICION_VERSION = "#v = :esperada"
_NOMBRES_VERSION = {"#v": "version"}
_DIAS_DEL_CUPO = 2  # el contador caduca dos días después de empezar su día (como el ADR 0019)


class RepositorioDeTicketsDynamoDB:
    def __init__(
        self,
        cliente: DynamoDBClient,
        nombre_tabla: str,
        cadena: CadenaDeUpcasters = CADENA,
        tamano_pagina: int | None = None,
    ) -> None:
        """`cadena` y `tamano_pagina` solo se cambian en los tests."""
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._cadena = cadena
        self._tamano_pagina = tamano_pagina
        self._serializador = TypeSerializer()
        self._deserializador = TypeDeserializer()

    # --- Escrituras ----------------------------------------------------------------------

    def crear_con_cupo(self, usuario_id: str, ticket: Ticket, dia: date, limite: int) -> bool:
        caduca = datetime.combine(dia, time.min, tzinfo=UTC) + timedelta(days=_DIAS_DEL_CUPO)
        try:
            self._cliente.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self._tabla,
                            "Item": self._serializar(a_item(usuario_id, ticket, self._cadena)),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Update": {
                            "TableName": self._tabla,
                            "Key": self._serializar({"PK": pk(usuario_id), "SK": sk_cupo(dia)}),
                            "UpdateExpression": (
                                "ADD fotos :uno SET expiraEn = :caduca, tipoEntidad = :tipo"
                            ),
                            "ConditionExpression": "attribute_not_exists(fotos) OR fotos < :limite",
                            "ExpressionAttributeValues": self._serializar(
                                {
                                    ":uno": 1,
                                    ":limite": limite,
                                    ":caduca": int(caduca.timestamp()),
                                    ":tipo": TIPO_CUPO,
                                }
                            ),
                        }
                    },
                ]
            )
        except ClientError as error:
            if _codigo(error) != _TRANSACCION_CANCELADA:
                raise
            motivos = [m.get("Code") for m in error.response.get("CancellationReasons", [])]
            if motivos[:1] == ["ConditionalCheckFailed"]:
                raise TicketYaExiste() from None
            if motivos[1:2] == ["ConditionalCheckFailed"]:
                return False
            if "TransactionConflict" in motivos:
                raise TicketYaExiste() from None  # otra petición con el mismo id, a la vez
            raise
        return True

    def guardar(self, usuario_id: str, ticket: Ticket, version_esperada: int) -> None:
        item = a_item(usuario_id, ticket, self._cadena)
        try:
            self._cliente.put_item(
                TableName=self._tabla,
                Item=self._serializar(item),
                ConditionExpression=_CONDICION_VERSION,
                ExpressionAttributeNames=_NOMBRES_VERSION,
                ExpressionAttributeValues={":esperada": {"N": str(version_esperada)}},
                ReturnValuesOnConditionCheckFailure="ALL_OLD",
            )
        except ClientError as error:
            if _codigo(error) == _CONDICION_FALLIDA:
                anterior = error.response.get("Item")
                if self._es_el_mismo(anterior, item):
                    return  # reintento de una escritura que ya se aplicó
                raise _no_encontrado_o_version_distinta(anterior) from None
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise VersionDistinta() from None
            raise

    def eliminar(self, usuario_id: str, id_: str, version_esperada: int) -> None:
        try:
            self._cliente.delete_item(
                TableName=self._tabla,
                Key=self._clave(usuario_id, id_),
                ConditionExpression=_CONDICION_VERSION,
                ExpressionAttributeNames=_NOMBRES_VERSION,
                ExpressionAttributeValues={":esperada": {"N": str(version_esperada)}},
                ReturnValuesOnConditionCheckFailure="ALL_OLD",
            )
        except ClientError as error:
            if _codigo(error) == _CONDICION_FALLIDA:
                raise _no_encontrado_o_version_distinta(error.response.get("Item")) from None
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise VersionDistinta() from None
            raise

    # --- Lecturas ------------------------------------------------------------------------

    def obtener(self, usuario_id: str, id_: str) -> Ticket | None:
        respuesta = self._cliente.get_item(
            TableName=self._tabla, Key=self._clave(usuario_id, id_), ConsistentRead=True
        )
        item = respuesta.get("Item")
        return None if item is None else desde_item(self._deserializar(item), self._cadena)

    def listar(self, usuario_id: str, *, limite: int) -> list[Ticket]:
        # begins_with(SK, "RECEIPT#") no incluye el cupo: su SK empieza por "RECEIPTQUOTA#",
        # que no tiene "#" tras "RECEIPT".
        consulta: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            "ExpressionAttributeValues": {
                ":pk": {"S": pk(usuario_id)},
                ":prefijo": {"S": PREFIJO_SK},
            },
            "ConsistentRead": True,
        }
        tickets: list[Ticket] = []
        while len(tickets) < limite:
            restantes = limite - len(tickets)
            consulta["Limit"] = min(self._tamano_pagina or restantes, restantes)
            respuesta = self._cliente.query(**consulta)
            tickets.extend(
                desde_item(self._deserializar(item), self._cadena)
                for item in respuesta.get("Items", [])
            )
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                break
            consulta["ExclusiveStartKey"] = siguiente
        return tickets

    # --- Utilidades ----------------------------------------------------------------------

    def _clave(self, usuario_id: str, id_: str) -> dict[str, Any]:
        return {"PK": {"S": pk(usuario_id)}, "SK": {"S": sk(id_)}}

    def _serializar(self, item: dict[str, Any]) -> dict[str, Any]:
        return {nombre: self._serializador.serialize(valor) for nombre, valor in item.items()}

    def _deserializar(self, item: dict[str, Any]) -> dict[str, Any]:
        return {nombre: self._deserializador.deserialize(valor) for nombre, valor in item.items()}

    def _es_el_mismo(self, devuelto: object, item: dict[str, Any]) -> bool:
        """¿El ítem que devuelve ALL_OLD es exactamente el que se quería escribir?"""
        return isinstance(devuelto, dict) and self._deserializar(devuelto) == item


def _codigo(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))


def _no_encontrado_o_version_distinta(item_anterior: object) -> Exception:
    """Con ALL_OLD, si la condición falla y el ítem existía, DynamoDB lo devuelve."""
    if item_anterior:
        return VersionDistinta()
    return TicketNoEncontrado()
