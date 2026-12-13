"""Adaptador: las marcas de envío del resumen en `finanzas-datos` (ADR 0026, D3).

Un ítem por persona y mes:
    PK = USER#<usuario>, SK = RESUMENIA#<YYYY-MM>
    tipoEntidad = MarcaResumenIA, schemaVersion = 1, creadoEn, actualizadoEn, expiraEn

- `marcar`: `PutItem` con `attribute_not_exists(PK)`, **antes** de enviar (CLAUDE.md 3.5).
  `creadoEn` es el momento de la marca, no el del envío.
- `desmarcar`: `DeleteItem` con `attribute_not_exists(PK) OR tipoEntidad = :tipo`: idempotente
  y, si un fallo de código apuntara a otro ítem, no lo borra (revisión de seguridad, R2). Solo
  lo llama quien acaba de marcar y no ha podido enviar.
- `ya_enviado`: lectura consistente, para no llamar a la IA si ya se envió.

No es editable (sin `version`) y su `tipoEntidad` no está en el filtro del stream.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

from compartido.mes import Mes
from contextos.resumen_ia.aplicacion.reloj import Reloj
from contextos.resumen_ia.infraestructura.caducidad import expira_en

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

TIPO_ENTIDAD = "MarcaResumenIA"
VERSION_ESQUEMA = 1
PREFIJO_SK = "RESUMENIA#"


def _clave(usuario_id: str, mes: Mes) -> dict[str, dict[str, str]]:
    return {"PK": {"S": f"USER#{usuario_id}"}, "SK": {"S": f"{PREFIJO_SK}{mes}"}}


class MarcasDeEnvioDynamoDB:
    def __init__(self, cliente: DynamoDBClient, nombre_tabla: str, reloj: Reloj) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._reloj = reloj

    def ya_enviado(self, usuario_id: str, mes: Mes) -> bool:
        respuesta = self._cliente.get_item(
            TableName=self._tabla,
            Key=_clave(usuario_id, mes),
            ProjectionExpression="PK",
            ConsistentRead=True,
        )
        return "Item" in respuesta

    def marcar(self, usuario_id: str, mes: Mes) -> bool:
        ahora = self._reloj().strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            self._cliente.put_item(
                TableName=self._tabla,
                Item={
                    **_clave(usuario_id, mes),
                    "tipoEntidad": {"S": TIPO_ENTIDAD},
                    "schemaVersion": {"N": str(VERSION_ESQUEMA)},
                    "creadoEn": {"S": ahora},
                    "actualizadoEn": {"S": ahora},  # nunca cambia: igual que creadoEn
                    "expiraEn": {"N": str(expira_en(mes))},
                },
                ConditionExpression="attribute_not_exists(PK)",
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def desmarcar(self, usuario_id: str, mes: Mes) -> None:
        self._cliente.delete_item(
            TableName=self._tabla,
            Key=_clave(usuario_id, mes),
            ConditionExpression="attribute_not_exists(PK) OR tipoEntidad = :tipo",
            ExpressionAttributeValues={":tipo": {"S": TIPO_ENTIDAD}},
        )
