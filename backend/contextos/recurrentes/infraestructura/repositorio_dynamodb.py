"""Adaptador: el repositorio de recurrentes sobre la tabla `finanzas-datos`.

Implementa el puerto `RepositorioDeRecurrentes` con el cliente de bajo nivel de DynamoDB,
con la misma técnica que el de transacciones (ver su docstring):
- crear: `attribute_not_exists(PK)` → crear dos veces no duplica.
- editar: `PutItem` del ítem **completo** con `version = :esperada` (sin ítems mezcla de dos
  versiones del esquema).
- eliminar: `DeleteItem` con `version = :esperada`.
- 404 frente a 412 con una sola escritura: `ReturnValuesOnConditionCheckFailure=ALL_OLD`.
- Reintentos internos de boto3: si la condición falla y lo guardado es exactamente lo que se
  quería escribir, era nuestra escritura anterior; no es un conflicto.
- `TransactionConflict` (otra escritura en curso sobre el ítem) → `VersionDistinta` (412).

Solo toca los ítems `REC#` (su dueño es este contexto, docs/modelo-datos.md). El ítem completo
lleva también `GSI1PK` y la marca del mes, que la edición conserva (la lee antes, ADR 0023).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from compartido.upcasters import CadenaDeUpcasters
from contextos.recurrentes.dominio.errores import (
    RecurrenteNoEncontrado,
    RecurrenteYaExiste,
    VersionDistinta,
)
from contextos.recurrentes.dominio.recurrente import Recurrente
from contextos.recurrentes.infraestructura.item_recurrente import (
    CADENA,
    PREFIJO_SK,
    a_item,
    desde_item,
    pk,
    sk,
)

if TYPE_CHECKING:
    # Solo para mypy: boto3-stubs es de desarrollo y no existe en el runtime de Lambda.
    from mypy_boto3_dynamodb.client import DynamoDBClient

_CONDICION_FALLIDA = "ConditionalCheckFailedException"
_CONFLICTO_DE_TRANSACCION = "TransactionConflictException"
# "#v" y no "version" a secas: así no hay que saber si es una palabra reservada de DynamoDB.
_CONDICION_VERSION = "#v = :esperada"
_NOMBRES_VERSION = {"#v": "version"}


class RepositorioDeRecurrentesDynamoDB:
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

    def crear(self, usuario_id: str, recurrente: Recurrente) -> None:
        item = a_item(usuario_id, recurrente, self._cadena)
        try:
            self._cliente.put_item(
                TableName=self._tabla,
                Item=self._serializar(item),
                ConditionExpression="attribute_not_exists(PK)",
                ReturnValuesOnConditionCheckFailure="ALL_OLD",
            )
        except ClientError as error:
            if _codigo(error) == _CONDICION_FALLIDA:
                if self._es_el_mismo(error.response.get("Item"), item):
                    return  # reintento de una escritura que ya se aplicó
                raise RecurrenteYaExiste() from error
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise RecurrenteYaExiste() from error
            raise

    def guardar_edicion(
        self, usuario_id: str, recurrente: Recurrente, version_esperada: int
    ) -> None:
        item = a_item(usuario_id, recurrente, self._cadena)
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
                    return  # reintento de una edición que ya se aplicó
                raise _no_encontrado_o_version_distinta(anterior) from error
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise VersionDistinta() from error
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
                raise _no_encontrado_o_version_distinta(error.response.get("Item")) from error
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise VersionDistinta() from error
            raise

    # --- Lecturas ------------------------------------------------------------------------

    def obtener(self, usuario_id: str, id_: str) -> Recurrente | None:
        # Lectura fuerte: ve lo que se acaba de escribir (p. ej. editar justo tras crear).
        respuesta = self._cliente.get_item(
            TableName=self._tabla, Key=self._clave(usuario_id, id_), ConsistentRead=True
        )
        item = respuesta.get("Item")
        return None if item is None else desde_item(self._deserializar(item), self._cadena)

    def listar(self, usuario_id: str, *, limite: int) -> list[Recurrente]:
        consulta: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            "ExpressionAttributeValues": {
                ":pk": {"S": pk(usuario_id)},
                ":prefijo": {"S": PREFIJO_SK},
            },
            "ConsistentRead": True,
        }
        recurrentes: list[Recurrente] = []
        while len(recurrentes) < limite:
            # Limit acota lo que se lee (y se paga): nunca más de lo que falta.
            restantes = limite - len(recurrentes)
            consulta["Limit"] = min(self._tamano_pagina or restantes, restantes)
            respuesta = self._cliente.query(**consulta)
            recurrentes.extend(
                desde_item(self._deserializar(item), self._cadena)
                for item in respuesta.get("Items", [])
            )
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                break
            consulta["ExclusiveStartKey"] = siguiente
        return recurrentes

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
    return RecurrenteNoEncontrado()
