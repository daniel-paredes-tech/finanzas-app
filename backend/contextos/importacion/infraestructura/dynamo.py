"""Piezas comunes de los adaptadores DynamoDB de importacion (sin negocio)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError

ESQUEMA = 1
CONDICION_FALLIDA = "ConditionalCheckFailedException"
TRANSACCION_CANCELADA = "TransactionCanceledException"
_FORMATO = "%Y-%m-%dT%H:%M:%SZ"
_serializador = TypeSerializer()
_deserializador = TypeDeserializer()


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def instante(momento: datetime) -> str:
    return momento.astimezone(UTC).strftime(_FORMATO)


def leer_instante(texto: object) -> datetime:
    return datetime.strptime(str(texto), _FORMATO).replace(tzinfo=UTC)


def escribir(item: dict[str, Any]) -> dict[str, Any]:
    return {k: _serializador.serialize(v) for k, v in item.items()}


def leer(crudo: dict[str, Any]) -> dict[str, Any]:
    return {k: _deserializador.deserialize(v) for k, v in crudo.items()}


def codigo(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", ""))
