"""Adaptador: el repositorio de presupuestos sobre la tabla `finanzas-datos`.

La misma técnica que el de plantillas (ver su docstring):
- crear: `attribute_not_exists(PK)`. Crear sobre uno existente es `PresupuestoYaExiste` (la API
  responde 412, ADR 0022), salvo que lo guardado sea exactamente este ítem: un reintento interno
  de boto3 de una escritura que ya se aplicó (lleva el mismo `creadoEn`).
- editar: `PutItem` del ítem completo con `version = :esperada`.
- eliminar: `DeleteItem` con `version = :esperada`.
- 404 frente a 412 con una sola escritura: `ReturnValuesOnConditionCheckFailure=ALL_OLD`.
- `TransactionConflict` (otra escritura en curso sobre el ítem) → 412.

Solo toca los ítems `BUDGET#` (su dueño es este contexto, docs/modelo-datos.md).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from compartido.upcasters import CadenaDeUpcasters
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.errores import (
    PresupuestoNoEncontrado,
    PresupuestoYaExiste,
    VersionDistinta,
)
from contextos.presupuestos.dominio.presupuesto import Presupuesto
from contextos.presupuestos.infraestructura.item_presupuesto import (
    CADENA,
    PREFIJO_SK,
    a_item,
    desde_item,
    pk,
    sk,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

_CONDICION_FALLIDA = "ConditionalCheckFailedException"
_CONFLICTO_DE_TRANSACCION = "TransactionConflictException"
_CONDICION_VERSION = "#v = :esperada"
_NOMBRES_VERSION = {"#v": "version"}


class RepositorioDePresupuestosDynamoDB:
    def __init__(
        self, cliente: DynamoDBClient, nombre_tabla: str, cadena: CadenaDeUpcasters = CADENA
    ) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._cadena = cadena
        self._serializador = TypeSerializer()
        self._deserializador = TypeDeserializer()

    # --- Escrituras ----------------------------------------------------------------------

    def crear(self, usuario_id: str, presupuesto: Presupuesto) -> None:
        item = a_item(usuario_id, presupuesto, self._cadena)
        try:
            self._cliente.put_item(
                TableName=self._tabla,
                Item=self._serializar(item),
                ConditionExpression="attribute_not_exists(PK)",
                ReturnValuesOnConditionCheckFailure="ALL_OLD",
            )
        except ClientError as error:
            if _codigo(error) == _CONDICION_FALLIDA:
                anterior = error.response.get("Item")
                # Un reintento interno de boto3 de un PutItem que ya se aplicó encuentra
                # exactamente este ítem (creadoEn incluido): era nuestra escritura, no un 412
                # (revisión de arquitectura de la etapa 7, R1).
                if isinstance(anterior, dict) and self._deserializar(anterior) == item:
                    return
                raise PresupuestoYaExiste() from error
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise PresupuestoYaExiste() from error
            raise

    def guardar_edicion(
        self, usuario_id: str, presupuesto: Presupuesto, version_esperada: int
    ) -> None:
        item = a_item(usuario_id, presupuesto, self._cadena)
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
                if isinstance(anterior, dict) and self._deserializar(anterior) == item:
                    return  # reintento de una edición que ya se aplicó
                raise _no_encontrado_o_version_distinta(anterior) from error
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise VersionDistinta() from error
            raise

    def eliminar(self, usuario_id: str, categoria: CategoriaGasto, version_esperada: int) -> None:
        try:
            self._cliente.delete_item(
                TableName=self._tabla,
                Key=self._clave(usuario_id, categoria),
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

    def obtener(self, usuario_id: str, categoria: CategoriaGasto) -> Presupuesto | None:
        respuesta = self._cliente.get_item(
            TableName=self._tabla, Key=self._clave(usuario_id, categoria), ConsistentRead=True
        )
        item = respuesta.get("Item")
        return None if item is None else desde_item(self._deserializar(item), self._cadena)

    def listar(self, usuario_id: str) -> list[Presupuesto]:
        """Como mucho 12 (uno por categoría): cabe en una página, pero se sigue la paginación."""
        consulta: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            "ExpressionAttributeValues": {
                ":pk": {"S": pk(usuario_id)},
                ":prefijo": {"S": PREFIJO_SK},
            },
            "ConsistentRead": True,
        }
        presupuestos: list[Presupuesto] = []
        while True:
            respuesta = self._cliente.query(**consulta)
            presupuestos.extend(
                desde_item(self._deserializar(item), self._cadena)
                for item in respuesta.get("Items", [])
            )
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                return presupuestos
            consulta["ExclusiveStartKey"] = siguiente

    # --- Utilidades ----------------------------------------------------------------------

    def _clave(self, usuario_id: str, categoria: CategoriaGasto) -> dict[str, Any]:
        return {"PK": {"S": pk(usuario_id)}, "SK": {"S": sk(categoria)}}

    def _serializar(self, item: dict[str, Any]) -> dict[str, Any]:
        return {nombre: self._serializador.serialize(valor) for nombre, valor in item.items()}

    def _deserializar(self, item: dict[str, Any]) -> dict[str, Any]:
        return {nombre: self._deserializador.deserialize(valor) for nombre, valor in item.items()}


def _codigo(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))


def _no_encontrado_o_version_distinta(item_anterior: object) -> Exception:
    """Con ALL_OLD, si la condición falla y el ítem existía, DynamoDB lo devuelve."""
    if item_anterior:
        return VersionDistinta()
    return PresupuestoNoEncontrado()
