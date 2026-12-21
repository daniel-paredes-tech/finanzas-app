"""Adaptador: las marcas de aviso en `finanzas-datos` (ADR 0022).

Un ítem por usuario, categoría y mes:
    PK = USER#<usuario>, SK = AVISOPRES#<categoria>#<YYYY-MM>
    tipoEntidad = MarcaDeAviso, schemaVersion = 1, creadoEn, actualizadoEn, expiraEn

- `marcar`: `PutItem` con `attribute_not_exists(PK)`. De dos entregas del mismo evento, solo
  una marca (CLAUDE.md 3.5).
- `desmarcar`: `DeleteItem` sin condición (idempotente). Solo lo llama quien acaba de marcar y
  no ha podido enviar: nadie más puede haber avisado entre medias, porque la marca existía.
- `expiraEn` (TTL): el primer día del **segundo** mes siguiente. Un mes pasado ya no se avisa
  (decisión D6), así que la marca solo hace falta mientras su mes es el actual o futuro.

No es editable (sin `version`) y su `tipoEntidad` no está en el filtro del stream: no produce
eventos.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

from compartido.mes import Mes
from contextos.presupuestos.aplicacion.reloj import Reloj
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

TIPO_ENTIDAD = "MarcaDeAviso"
VERSION_ESQUEMA = 1
PREFIJO_SK = "AVISOPRES#"


def sk(categoria: CategoriaGasto, mes: Mes) -> str:
    return f"{PREFIJO_SK}{categoria.value}#{mes}"


def expira_en(mes: Mes) -> int:
    """Segundos desde epoch del primer día del segundo mes siguiente, en UTC."""
    caducidad = mes.desplazar(2)
    return int(datetime(caducidad.anio, caducidad.numero, 1, tzinfo=UTC).timestamp())


class MarcasDeAvisoDynamoDB:
    def __init__(self, cliente: DynamoDBClient, nombre_tabla: str, reloj: Reloj) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._reloj = reloj

    def marcar(self, usuario_id: str, categoria: CategoriaGasto, mes: Mes) -> bool:
        ahora = self._reloj().strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            self._cliente.put_item(
                TableName=self._tabla,
                Item={
                    "PK": {"S": f"USER#{usuario_id}"},
                    "SK": {"S": sk(categoria, mes)},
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

    def desmarcar(self, usuario_id: str, categoria: CategoriaGasto, mes: Mes) -> None:
        self._cliente.delete_item(
            TableName=self._tabla,
            Key={"PK": {"S": f"USER#{usuario_id}"}, "SK": {"S": sk(categoria, mes)}},
        )

    def ultimo_aviso_desde(
        self, usuario_id: str, categoria: CategoriaGasto, desde: Mes
    ) -> Mes | None:
        """Mejora 05: la marca más reciente de la categoría desde `desde` (una Query hacia
        atrás de un solo ítem; las SK `AVISOPRES#<categoria>#<YYYY-MM>` se ordenan por mes)."""
        respuesta = self._cliente.query(
            TableName=self._tabla,
            KeyConditionExpression="PK = :pk AND SK BETWEEN :desde AND :hasta",
            ExpressionAttributeValues={
                ":pk": {"S": f"USER#{usuario_id}"},
                ":desde": {"S": sk(categoria, desde)},
                ":hasta": {"S": f"{PREFIJO_SK}{categoria.value}#9999-12"},
            },
            ScanIndexForward=False,
            Limit=1,
            ConsistentRead=True,
        )
        items = respuesta.get("Items", [])
        if not items:
            return None
        return Mes.desde_texto(str(items[0]["SK"]["S"]).rsplit("#", 1)[-1])
