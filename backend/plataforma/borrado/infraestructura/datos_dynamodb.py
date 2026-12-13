"""Adaptador: los ítems `PK = USER#<sub>` de `finanzas-datos` (ADR 0027).

- `claves`: `Query` por la PK, con lectura consistente y solo la SK, paginando.
- `borrar`: `BatchWriteItem` en lotes de 25 (el máximo), reintentando lo no procesado.
  Sin condiciones: un ítem que ya no existe se "borra" sin error, así que repetir es seguro.
"""

from __future__ import annotations

import time
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

TAMANO_DE_LOTE = 25
REINTENTOS = 5


class LoteSinProcesar(Exception):
    """DynamoDB sigue devolviendo ítems sin procesar tras los reintentos."""


class DatosDelUsuarioDynamoDB:
    def __init__(
        self, cliente: DynamoDBClient, nombre_tabla: str, tamano_de_pagina: int = 1000
    ) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._tamano_de_pagina = tamano_de_pagina

    def claves(self, usuario_id: str) -> list[str]:
        parametros: dict[str, Any] = {
            "TableName": self._tabla,
            "KeyConditionExpression": "PK = :pk",
            "ExpressionAttributeValues": {":pk": {"S": f"USER#{usuario_id}"}},
            "ProjectionExpression": "SK",
            "ConsistentRead": True,
            "Limit": self._tamano_de_pagina,
        }
        claves: list[str] = []
        while True:
            pagina = self._cliente.query(**parametros)
            claves += [item["SK"]["S"] for item in pagina.get("Items", [])]
            if "LastEvaluatedKey" not in pagina:
                return claves
            parametros["ExclusiveStartKey"] = pagina["LastEvaluatedKey"]

    def borrar(self, usuario_id: str, claves: Sequence[str]) -> None:
        pk = f"USER#{usuario_id}"
        for inicio in range(0, len(claves), TAMANO_DE_LOTE):
            peticiones: list[Any] = [
                {"DeleteRequest": {"Key": {"PK": {"S": pk}, "SK": {"S": sk}}}}
                for sk in claves[inicio : inicio + TAMANO_DE_LOTE]
            ]
            self._escribir_lote(peticiones)

    def _escribir_lote(self, peticiones: list[Any]) -> None:
        pendientes = {self._tabla: peticiones}
        for intento in range(REINTENTOS):
            respuesta = self._cliente.batch_write_item(RequestItems=pendientes)
            pendientes = respuesta.get("UnprocessedItems", {})
            if not pendientes:
                return
            time.sleep(0.2 * 2**intento)  # espera exponencial ante el throttling
        raise LoteSinProcesar("Quedan ítems sin borrar en un lote.")
