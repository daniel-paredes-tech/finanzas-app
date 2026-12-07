"""Adaptador: el repositorio de transacciones sobre la tabla `finanzas-datos`.

Implementa el puerto `RepositorioDeTransacciones` con el cliente de bajo nivel de DynamoDB
(el mismo formato `{"S": "..."}` que la CLI). Se usa el cliente, y no el `Table` del recurso,
porque `TransactWriteItems` solo existe en el cliente, y así todo va en un único formato.

Escrituras condicionales (CLAUDE.md 3.4 y 3.5):
- crear: `attribute_not_exists(PK)` → crear dos veces no duplica.
- editar sin cambiar la fecha: `PutItem` del ítem **completo** con `version = :esperada`.
  Completo, y no un `UpdateItem` de algunos atributos: si el ítem se leyó en una versión
  antigua y los upcasters renombraron algo, no queda un ítem mezcla de dos versiones.
- editar cambiando la fecha (ADR 0002): `TransactWriteItems` con el `Delete` condicional del
  viejo y el `Put` del nuevo con `attribute_not_exists(PK)`. O los dos, o ninguno.
- eliminar: `DeleteItem` con `version = :esperada`.

404 frente a 412 con una sola escritura: `ReturnValuesOnConditionCheckFailure=ALL_OLD` hace
que DynamoDB devuelva el ítem cuando la condición falla. Si lo devuelve, existía con otra
versión (412); si no, no existía (404).

Reintentos internos de boto3 (CLAUDE.md 3.5): botocore reintenta un `PutItem` si se pierde la
respuesta, aunque DynamoDB ya lo hubiera aplicado. El reintento choca con su propia condición.
Por eso, si la condición falla y el ítem devuelto (`ALL_OLD`) es **exactamente** el que se
quería escribir, no es un conflicto: es nuestra escritura anterior. `TransactWriteItems` no lo
necesita: botocore le pone un `ClientRequestToken` y DynamoDB descarta la repetición.

`TransactionConflict` (otra escritura en curso sobre el mismo ítem) se trata como
`VersionDistinta`: alguien está cambiando el ítem; el cliente relee y reintenta (412).
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from compartido.mes import Mes
from compartido.upcasters import CadenaDeUpcasters
from contextos.transacciones.aplicacion.repositorio import ResultadoDeSolicitud
from contextos.transacciones.dominio.errores import (
    TransaccionNoEncontrada,
    TransaccionYaExiste,
    VersionDistinta,
)
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.item_transaccion import (
    CADENA,
    a_item,
    desde_item,
    pk,
    prefijo_sk_del_mes,
    sk,
)

if TYPE_CHECKING:
    # Solo para mypy: boto3-stubs es de desarrollo y no existe en el runtime de Lambda.
    from mypy_boto3_dynamodb.client import DynamoDBClient

_CONDICION_FALLIDA = "ConditionalCheckFailedException"
_TRANSACCION_CANCELADA = "TransactionCanceledException"
_CONFLICTO_DE_TRANSACCION = "TransactionConflictException"
# "#v" y no "version" a secas: así no hay que saber si es una palabra reservada de DynamoDB.
_CONDICION_VERSION = "#v = :esperada"
_NOMBRES_VERSION = {"#v": "version"}


class RepositorioDeTransaccionesDynamoDB:
    def __init__(
        self,
        cliente: DynamoDBClient,
        nombre_tabla: str,
        cadena: CadenaDeUpcasters = CADENA,
        tamano_pagina: int | None = None,
        correlacion: Callable[[], str | None] = lambda: None,
    ) -> None:
        """`cadena` y `tamano_pagina` solo se cambian en los tests (upcasters de prueba y
        páginas pequeñas para probar la paginación).

        `correlacion` devuelve el `correlation_id` de la petición en curso (el handler le pasa
        `logger.get_correlation_id`). Se guarda en cada ítem escrito para que el publicador de
        eventos lo lleve a los eventos (ADR 0015). Es una función, y no un valor, porque el
        repositorio se crea una vez por arranque en frío y la petición cambia en cada invocación.
        """
        self._cliente = cliente
        self._correlacion = correlacion
        self._tabla = nombre_tabla
        self._cadena = cadena
        self._tamano_pagina = tamano_pagina
        self._serializador = TypeSerializer()
        self._deserializador = TypeDeserializer()

    # --- Escrituras ----------------------------------------------------------------------

    def crear(self, usuario_id: str, transaccion: Transaccion) -> None:
        item = self._a_item(usuario_id, transaccion)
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
                raise TransaccionYaExiste() from error
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise TransaccionYaExiste() from error
            raise

    def guardar_edicion(
        self,
        usuario_id: str,
        fecha_anterior: date,
        transaccion: Transaccion,
        version_esperada: int,
    ) -> None:
        if transaccion.fecha == fecha_anterior:
            self._sustituir(usuario_id, transaccion, version_esperada)
        else:
            self._mover(usuario_id, fecha_anterior, transaccion, version_esperada)

    def eliminar(
        self,
        usuario_id: str,
        fecha: date,
        id_: str,
        version_esperada: int,
        *,
        dejar_marca: bool = False,
    ) -> None:
        if dejar_marca:
            self._eliminar_con_marca(usuario_id, fecha, id_, version_esperada)
            return
        try:
            self._cliente.delete_item(
                TableName=self._tabla,
                Key=self._clave(usuario_id, fecha, id_),
                ConditionExpression=_CONDICION_VERSION,
                ExpressionAttributeNames=_NOMBRES_VERSION,
                ExpressionAttributeValues={":esperada": {"N": str(version_esperada)}},
                ReturnValuesOnConditionCheckFailure="ALL_OLD",
            )
        except ClientError as error:
            if _codigo(error) == _CONDICION_FALLIDA:
                raise _no_encontrada_o_version_distinta(error.response.get("Item")) from error
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise VersionDistinta() from error
            raise

    def _eliminar_con_marca(
        self, usuario_id: str, fecha: date, id_: str, version_esperada: int
    ) -> None:
        """Delete del TX# y Put de la marca TXBORRADA# en una sola transacción (ADR 0020, D4)."""
        try:
            self._cliente.transact_write_items(
                TransactItems=[
                    {
                        "Delete": {
                            "TableName": self._tabla,
                            "Key": self._clave(usuario_id, fecha, id_),
                            "ConditionExpression": _CONDICION_VERSION,
                            "ExpressionAttributeNames": _NOMBRES_VERSION,
                            "ExpressionAttributeValues": {
                                ":esperada": {"N": str(version_esperada)}
                            },
                            "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self._tabla,
                            "Item": self._serializar(_marca_de_borrado(usuario_id, id_)),
                        }
                    },
                ]
            )
        except ClientError as error:
            if _codigo(error) != _TRANSACCION_CANCELADA:
                raise
            motivos = error.response.get("CancellationReasons", [])
            codigos = [motivo.get("Code") for motivo in motivos]
            if "TransactionConflict" in codigos:
                raise VersionDistinta() from error
            if codigos[:1] == ["ConditionalCheckFailed"]:
                raise _no_encontrada_o_version_distinta(motivos[0].get("Item")) from error
            raise

    def crear_solicitada(self, usuario_id: str, transaccion: Transaccion) -> ResultadoDeSolicitud:
        """Put del TX# si no existe + ConditionCheck de que no hay marca, juntos (ADR 0020)."""
        try:
            self._cliente.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self._tabla,
                            "Item": self._serializar(self._a_item(usuario_id, transaccion)),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "ConditionCheck": {
                            "TableName": self._tabla,
                            "Key": {
                                "PK": {"S": pk(usuario_id)},
                                "SK": {"S": f"{PREFIJO_MARCA}{transaccion.id}"},
                            },
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                ]
            )
        except ClientError as error:
            if _codigo(error) != _TRANSACCION_CANCELADA:
                raise
            codigos = [m.get("Code") for m in error.response.get("CancellationReasons", [])]
            # La marca gana: aunque el TX# también exista (no debería), lo borrado no vuelve.
            if codigos[1:2] == ["ConditionalCheckFailed"]:
                return ResultadoDeSolicitud.BORRADA_A_PROPOSITO
            if codigos[:1] == ["ConditionalCheckFailed"]:
                return ResultadoDeSolicitud.YA_EXISTIA
            raise
        return ResultadoDeSolicitud.CREADA

    def _sustituir(self, usuario_id: str, transaccion: Transaccion, version_esperada: int) -> None:
        item = self._a_item(usuario_id, transaccion)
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
                raise _no_encontrada_o_version_distinta(anterior) from error
            if _codigo(error) == _CONFLICTO_DE_TRANSACCION:
                raise VersionDistinta() from error
            raise

    def _mover(
        self,
        usuario_id: str,
        fecha_anterior: date,
        transaccion: Transaccion,
        version_esperada: int,
    ) -> None:
        try:
            self._cliente.transact_write_items(
                TransactItems=[
                    {
                        "Delete": {
                            "TableName": self._tabla,
                            "Key": self._clave(usuario_id, fecha_anterior, transaccion.id),
                            "ConditionExpression": _CONDICION_VERSION,
                            "ExpressionAttributeNames": _NOMBRES_VERSION,
                            "ExpressionAttributeValues": {
                                ":esperada": {"N": str(version_esperada)}
                            },
                            "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
                        }
                    },
                    {
                        "Put": {
                            "TableName": self._tabla,
                            "Item": self._serializar(self._a_item(usuario_id, transaccion)),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                ]
            )
        except ClientError as error:
            if _codigo(error) != _TRANSACCION_CANCELADA:
                raise
            # Un motivo por operación, en el mismo orden: [Delete, Put].
            motivos = error.response.get("CancellationReasons", [])
            codigos = [motivo.get("Code") for motivo in motivos]
            if "TransactionConflict" in codigos:
                raise VersionDistinta() from error
            if codigos[:1] == ["ConditionalCheckFailed"]:
                raise _no_encontrada_o_version_distinta(motivos[0].get("Item")) from error
            if codigos[1:2] == ["ConditionalCheckFailed"]:
                raise TransaccionYaExiste() from error
            raise

    # --- Lecturas ------------------------------------------------------------------------

    def obtener(self, usuario_id: str, fecha: date, id_: str) -> Transaccion | None:
        # Lectura fuerte: ve lo que se acaba de escribir (p. ej. editar justo tras crear).
        respuesta = self._cliente.get_item(
            TableName=self._tabla, Key=self._clave(usuario_id, fecha, id_), ConsistentRead=True
        )
        item = respuesta.get("Item")
        return None if item is None else desde_item(self._deserializar(item), self._cadena)

    def listar_mes(self, usuario_id: str, mes: Mes, *, limite: int) -> list[Transaccion]:
        consulta: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            "ExpressionAttributeValues": {
                ":pk": {"S": pk(usuario_id)},
                ":prefijo": {"S": prefijo_sk_del_mes(mes)},
            },
            "ConsistentRead": True,
            # Hacia atrás: primero la SK mayor, es decir, la fecha más reciente.
            "ScanIndexForward": False,
        }

        transacciones: list[Transaccion] = []
        while len(transacciones) < limite:
            # Limit acota lo que se lee (y se paga): nunca más de lo que falta.
            restantes = limite - len(transacciones)
            consulta["Limit"] = min(self._tamano_pagina or restantes, restantes)
            respuesta = self._cliente.query(**consulta)
            transacciones.extend(
                desde_item(self._deserializar(item), self._cadena)
                for item in respuesta.get("Items", [])
            )
            # Una Query devuelve como mucho 1 MB (o Limit ítems): si hay más, sigue desde la
            # última clave que devolvió.
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                break
            consulta["ExclusiveStartKey"] = siguiente
        return transacciones

    # --- Utilidades ----------------------------------------------------------------------

    def _a_item(self, usuario_id: str, transaccion: Transaccion) -> dict[str, Any]:
        return a_item(usuario_id, transaccion, self._cadena, self._correlacion())

    def _clave(self, usuario_id: str, fecha: date, id_: str) -> dict[str, Any]:
        return {"PK": {"S": pk(usuario_id)}, "SK": {"S": sk(fecha, id_)}}

    def _serializar(self, item: dict[str, Any]) -> dict[str, Any]:
        return {nombre: self._serializador.serialize(valor) for nombre, valor in item.items()}

    def _deserializar(self, item: dict[str, Any]) -> dict[str, Any]:
        return {nombre: self._deserializador.deserialize(valor) for nombre, valor in item.items()}

    def _es_el_mismo(self, devuelto: object, item: dict[str, Any]) -> bool:
        """¿El ítem que devuelve ALL_OLD es exactamente el que se quería escribir?

        Se compara ya deserializado: Decimal(1250) == 1250, así que el formato de los números
        de DynamoDB no importa.
        """
        return isinstance(devuelto, dict) and self._deserializar(devuelto) == item


PREFIJO_MARCA = "TXBORRADA#"


def _marca_de_borrado(usuario_id: str, id_: str) -> dict[str, Any]:
    """Marca permanente de un ID determinista borrado a propósito (ADR 0020, D4). No es un
    `tipoEntidad` del filtro de Streams: no produce ningún evento."""
    return {
        "PK": pk(usuario_id),
        "SK": f"{PREFIJO_MARCA}{id_}",
        "tipoEntidad": "TransaccionBorrada",
        "schemaVersion": 1,
        "id": id_,
        "borradaEn": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def _codigo(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))


def _no_encontrada_o_version_distinta(item_anterior: object) -> Exception:
    """Con ALL_OLD, si la condición falla y el ítem existía, DynamoDB lo devuelve."""
    if item_anterior:
        return VersionDistinta()
    return TransaccionNoEncontrada()
