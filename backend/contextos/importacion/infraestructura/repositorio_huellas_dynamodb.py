"""Adaptador: las huellas (`IMPHUELLA#<fecha>#<importe con signo>#<idTx>`), ADR 0020 E8.

Formato (schemaVersion 1): tipoEntidad = HuellaTransaccion, idTransaccion, versionTx,
actualizadaEn; lápida: además eliminada = true y expiraEn (TTL). Escrituras condicionales por
`versionTx`, como las copias de informes (ADR 0017).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from contextos.importacion.dominio.huella import Huella
from contextos.importacion.infraestructura.dynamo import (
    CONDICION_FALLIDA,
    codigo,
    escribir,
    instante,
    leer,
    pk,
)
from contextos.importacion.infraestructura.esquemas import HUELLA, actualizar

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

PREFIJO = "IMPHUELLA#"
_MAS_NUEVA = "attribute_not_exists(PK) OR versionTx < :v"
_IGUAL_O_MAS_NUEVA = "attribute_not_exists(PK) OR versionTx <= :v"


def _prefijo(fecha: date, importe_con_signo: int) -> str:
    # La almohadilla final separa el importe: "-1250#" no encuentra las de "-12500#".
    return f"{PREFIJO}{fecha.isoformat()}#{importe_con_signo}#"


class RepositorioDeHuellasDynamoDB:
    def __init__(self, cliente: DynamoDBClient, nombre_tabla: str) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla

    def registrar(self, usuario_id: str, huella: Huella, ahora: datetime) -> None:
        self._escribir_si(self._item(usuario_id, huella, ahora), _MAS_NUEVA, huella.version_tx)

    def marcar_eliminada(
        self, usuario_id: str, huella: Huella, ahora: datetime, expira_en: datetime
    ) -> None:
        lapida = self._item(usuario_id, huella, ahora) | {
            "eliminada": True,
            "expiraEn": int(expira_en.timestamp()),
        }
        self._escribir_si(lapida, _IGUAL_O_MAS_NUEVA, huella.version_tx)

    def parecidas(self, usuario_id: str, fecha: date, importe_con_signo: int) -> list[str]:
        argumentos: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk AND begins_with(SK, :prefijo)",
            "FilterExpression": "attribute_not_exists(eliminada)",
            "ExpressionAttributeValues": escribir(
                {":pk": pk(usuario_id), ":prefijo": _prefijo(fecha, importe_con_signo)}
            ),
            # tipoEntidad y schemaVersion: los necesitan los upcasters.
            "ProjectionExpression": "idTransaccion, tipoEntidad, schemaVersion",
        }
        ids: list[str] = []
        while True:
            respuesta = self._cliente.query(**argumentos)
            ids.extend(
                str(actualizar(HUELLA, leer(i))["idTransaccion"])
                for i in respuesta.get("Items", [])
            )
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                return sorted(ids)
            argumentos["ExclusiveStartKey"] = siguiente

    def _item(self, usuario_id: str, huella: Huella, ahora: datetime) -> dict[str, Any]:
        return {
            "PK": pk(usuario_id),
            "SK": _prefijo(huella.fecha, huella.importe_con_signo) + huella.id_transaccion,
            "tipoEntidad": HUELLA.tipo_entidad,
            "schemaVersion": HUELLA.version_actual,
            "idTransaccion": huella.id_transaccion,
            "versionTx": huella.version_tx,
            "actualizadaEn": instante(ahora),
        }

    def _escribir_si(self, item: dict[str, Any], condicion: str, version: int) -> None:
        try:
            self._cliente.put_item(
                TableName=self._tabla,
                Item=escribir(item),
                ConditionExpression=condicion,
                ExpressionAttributeValues={":v": {"N": str(version)}},
            )
        except ClientError as error:
            if codigo(error) != CONDICION_FALLIDA:
                raise
            # Repetido o atrasado: justo lo que la condición evita. No es un error.
