"""Adaptador: las marcas de uso y los contadores de las plantillas en `finanzas-datos` (ADR 0018).

Formato (schemaVersion 1), en la partición `USER#<sub>`:
- `USOPLANTILLA#<plantilla>#<tx>`: tipoEntidad = UsoPlantilla, idPlantilla, idTransaccion,
  versionTx, actualizadoEn. Lápida: además, eliminada = true y expiraEn (TTL, segundos).
- `CONTEOUSOS#<plantilla>`: tipoEntidad = ConteoUsos, idPlantilla, usos, version, recalculadoEn.

Escrituras condicionales: una marca, por `versionTx` (si falla, el evento era repetido o
atrasado y no es un error); el contador, con bloqueo optimista. Solo toca esos dos prefijos (lo
comprueba un test de integración): el rol de la Lambda puede escribir en todo `USER#*`.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

from compartido.enteros import a_entero
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.plantillas.aplicacion.repositorio_usos import ConteoCambiado, ConteoGuardado
from contextos.plantillas.dominio.uso import UsoDePlantilla

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

# Una cadena de upcasters por tipoEntidad (CLAUDE.md 3.4): toda lectura pasa por ella.
USO = CadenaDeUpcasters("UsoPlantilla", version_actual=1, pasos={})
CONTEO = CadenaDeUpcasters("ConteoUsos", version_actual=1, pasos={})
_CONDICION_FALLIDA = "ConditionalCheckFailedException"
_MAS_NUEVA = "attribute_not_exists(PK) OR versionTx < :v"
_IGUAL_O_MAS_NUEVA = "attribute_not_exists(PK) OR versionTx <= :v"
PREFIJO_MARCA = "USOPLANTILLA#"
PREFIJO_CONTEO = "CONTEOUSOS#"


def _pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def _instante(momento: datetime) -> str:
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class RepositorioDeUsosDynamoDB:
    def __init__(
        self, cliente: DynamoDBClient, nombre_tabla: str, tamano_pagina: int | None = None
    ) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._tamano_pagina = tamano_pagina
        self._serializador = TypeSerializer()
        self._deserializador = TypeDeserializer()

    # --- Marcas ---------------------------------------------------------------------------

    def registrar_uso(self, usuario_id: str, uso: UsoDePlantilla, ahora: datetime) -> None:
        self._escribir_marca_si(self._marca(usuario_id, uso, ahora), _MAS_NUEVA, uso.version_tx)

    def marcar_eliminado(
        self, usuario_id: str, uso: UsoDePlantilla, ahora: datetime, expira_en: datetime
    ) -> None:
        lapida = self._marca(usuario_id, uso, ahora) | {
            "eliminada": True,
            "expiraEn": int(expira_en.timestamp()),
        }
        self._escribir_marca_si(lapida, _IGUAL_O_MAS_NUEVA, uso.version_tx)

    def contar_vivos(self, usuario_id: str, id_plantilla: str) -> int:
        argumentos: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            # La almohadilla final separa el id: "abc#" no encuentra las de "abc-2".
            "ExpressionAttributeValues": {
                ":pk": {"S": _pk(usuario_id)},
                ":prefijo": {"S": f"{PREFIJO_MARCA}{id_plantilla}#"},
            },
            "FilterExpression": "attribute_not_exists(eliminada)",
            "Select": "COUNT",
            # Tiene que ver la marca que acaba de escribir este mismo evento.
            "ConsistentRead": True,
        }
        total = 0
        for respuesta in self._paginas(argumentos):
            total += respuesta.get("Count", 0)
        return total

    # --- Contador -------------------------------------------------------------------------

    def obtener_conteo(self, usuario_id: str, id_plantilla: str) -> ConteoGuardado | None:
        respuesta = self._cliente.get_item(
            TableName=self._tabla,
            Key={"PK": {"S": _pk(usuario_id)}, "SK": {"S": f"{PREFIJO_CONTEO}{id_plantilla}"}},
            ConsistentRead=True,
        )
        crudo = respuesta.get("Item")
        if crudo is None:
            return None
        item = _actualizar(CONTEO, self._leer(crudo))
        return ConteoGuardado(
            usos=a_entero(item["usos"], "usos"), version=a_entero(item["version"], "version")
        )

    def guardar_conteo(
        self,
        usuario_id: str,
        id_plantilla: str,
        conteo: ConteoGuardado,
        version_esperada: int | None,
        ahora: datetime,
    ) -> None:
        item = {
            "PK": _pk(usuario_id),
            "SK": f"{PREFIJO_CONTEO}{id_plantilla}",
            "tipoEntidad": CONTEO.tipo_entidad,
            "schemaVersion": CONTEO.version_actual,
            "idPlantilla": id_plantilla,
            "usos": conteo.usos,
            "version": conteo.version,
            "recalculadoEn": _instante(ahora),
        }
        argumentos: dict[str, Any] = {"TableName": self._tabla, "Item": self._escribir(item)}
        if version_esperada is None:
            argumentos["ConditionExpression"] = "attribute_not_exists(PK)"
        else:
            argumentos["ConditionExpression"] = "version = :esperada"
            argumentos["ExpressionAttributeValues"] = {":esperada": {"N": str(version_esperada)}}
        try:
            self._cliente.put_item(**argumentos)
        except ClientError as error:
            if _codigo(error) == _CONDICION_FALLIDA:
                raise ConteoCambiado() from None
            raise

    def conteos_del_usuario(self, usuario_id: str) -> dict[str, int]:
        argumentos: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            "ExpressionAttributeValues": {
                ":pk": {"S": _pk(usuario_id)},
                ":prefijo": {"S": PREFIJO_CONTEO},
            },
            # tipoEntidad y schemaVersion: los necesitan los upcasters.
            "ProjectionExpression": "idPlantilla, usos, tipoEntidad, schemaVersion",
        }
        conteos: dict[str, int] = {}
        for respuesta in self._paginas(argumentos):
            for crudo in respuesta.get("Items", []):
                item = _actualizar(CONTEO, self._leer(crudo))
                conteos[str(item["idPlantilla"])] = a_entero(item["usos"], "usos")
        return conteos

    # --- Auxiliares -----------------------------------------------------------------------

    def _marca(self, usuario_id: str, uso: UsoDePlantilla, ahora: datetime) -> dict[str, Any]:
        return {
            "PK": _pk(usuario_id),
            "SK": f"{PREFIJO_MARCA}{uso.id_plantilla}#{uso.id_transaccion}",
            "tipoEntidad": USO.tipo_entidad,
            "schemaVersion": USO.version_actual,
            "idPlantilla": uso.id_plantilla,
            "idTransaccion": uso.id_transaccion,
            "versionTx": uso.version_tx,
            "actualizadoEn": _instante(ahora),
        }

    def _escribir_marca_si(self, item: dict[str, Any], condicion: str, version: int) -> None:
        try:
            self._cliente.put_item(
                TableName=self._tabla,
                Item=self._escribir(item),
                ConditionExpression=condicion,
                ExpressionAttributeValues={":v": {"N": str(version)}},
            )
        except ClientError as error:
            if _codigo(error) != _CONDICION_FALLIDA:
                raise
            # Repetido o atrasado: justo lo que la condición evita. No es un error.

    def _paginas(self, argumentos: dict[str, Any]) -> Any:
        if self._tamano_pagina is not None:
            argumentos["Limit"] = self._tamano_pagina
        while True:
            respuesta = self._cliente.query(**argumentos)
            yield respuesta
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                return
            argumentos["ExclusiveStartKey"] = siguiente

    def _escribir(self, item: dict[str, Any]) -> dict[str, Any]:
        return {k: self._serializador.serialize(v) for k, v in item.items()}

    def _leer(self, crudo: dict[str, Any]) -> dict[str, Any]:
        return {k: self._deserializador.deserialize(v) for k, v in crudo.items()}


class ConteoCorrupto(Exception):
    """El ítem no se puede llevar a la versión actual (sin versión, futura o de otro tipo)."""


def _actualizar(cadena: CadenaDeUpcasters, item: dict[str, Any]) -> dict[str, Any]:
    """El ítem en la versión actual. El mensaje no lleva el contenido: puede acabar en logs."""
    try:
        return cadena.actualizar(item)
    except ErrorDeUpcasters as error:
        raise ConteoCorrupto(f"{cadena.tipo_entidad} no válido ({type(error).__name__}).") from None


def _codigo(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))
