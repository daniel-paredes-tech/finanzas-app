"""Adaptador: la generación mensual sobre `finanzas-datos` y su índice `GSI1` (ADR 0023).

- `del_dia`: `Query` de `GSI1` con `GSI1PK = REC#DIA#<dd>`, paginada y con solo las claves
  (`ProjectionExpression`): los datos se vuelven a comprobar al marcar. Un GSI es de lectura
  **eventual**: puede no ver un cambio de hace un instante, por eso la marca repite las
  condiciones sobre el ítem real.
- `marcar`: `UpdateItem` del `REC#` con la condición
      attribute_exists(PK) AND activo = :si AND diaDelMes = :dia AND creadoEn <= :hasta
      AND (attribute_not_exists(ultimoMesGenerado) OR ultimoMesGenerado < :mes)
  que escribe `ultimoMesGenerado`, `fechaGenerada`, `correlationId`, `actualizadoEn` y sube
  `version` (así el ETag cambia y una edición con el ETag anterior da 412: no puede pisar la
  marca). `< :mes` compara textos `YYYY-MM`, que ordenan igual que los meses. Si la condición
  falla, no es un error: ya estaba generado, pausado, movido de día, borrado o creado después
  del instante que se procesa (`creadoEn <= :hasta`, textos ISO en UTC que ordenan como fechas;
  revisión de seguridad de la etapa 7, R1).

De esa escritura (un `MODIFY` que cambia `ultimoMesGenerado`) el publicador saca el evento
`TransaccionSolicitada` (`publicacion/traductor.py`).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from compartido.mes import Mes
from contextos.recurrentes.aplicacion.generacion import Candidato
from contextos.recurrentes.aplicacion.reloj import Reloj
from contextos.recurrentes.infraestructura.item_recurrente import (
    gsi1pk,
    instante_a_texto,
    pk,
    sk,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

INDICE = "GSI1"
_PREFIJO_GSI1SK = "USER#"

_CONDICION = (
    "attribute_exists(PK) AND activo = :si AND diaDelMes = :dia AND creadoEn <= :hasta"
    " AND (attribute_not_exists(ultimoMesGenerado) OR ultimoMesGenerado < :mes)"
)
_ACTUALIZACION = (
    "SET ultimoMesGenerado = :mes, fechaGenerada = :fecha, correlationId = :correlacion,"
    " actualizadoEn = :ahora, #v = #v + :uno"
)


class CandidatoCorrupto(Exception):
    """Una clave del índice sin la forma `USER#<usuario>#<id>`. Sin el valor."""


class GeneracionDynamoDB:
    def __init__(
        self,
        cliente: DynamoDBClient,
        nombre_tabla: str,
        reloj: Reloj,
        tamano_pagina: int | None = None,
    ) -> None:
        """`tamano_pagina` solo se cambia en los tests (para probar la paginación)."""
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._reloj = reloj
        self._tamano_pagina = tamano_pagina

    def del_dia(self, dia_del_mes: int) -> list[Candidato]:
        consulta: dict[str, Any] = {
            "TableName": self._tabla,
            "IndexName": INDICE,
            "KeyConditionExpression": "GSI1PK = :dia",
            "ExpressionAttributeValues": {":dia": {"S": gsi1pk(dia_del_mes)}},
            "ProjectionExpression": "GSI1SK",
        }
        if self._tamano_pagina:
            consulta["Limit"] = self._tamano_pagina
        candidatos: list[Candidato] = []
        while True:
            respuesta = self._cliente.query(**consulta)
            candidatos.extend(_candidato(i["GSI1SK"]["S"]) for i in respuesta.get("Items", []))
            siguiente = respuesta.get("LastEvaluatedKey")
            if not siguiente:
                return candidatos
            consulta["ExclusiveStartKey"] = siguiente

    def marcar(
        self,
        candidato: Candidato,
        dia_del_mes: int,
        mes: Mes,
        fecha: date,
        correlation_id: str,
        creado_hasta: datetime,
    ) -> bool:
        try:
            self._cliente.update_item(
                TableName=self._tabla,
                Key={"PK": {"S": pk(candidato.usuario_id)}, "SK": {"S": sk(candidato.id)}},
                ConditionExpression=_CONDICION,
                UpdateExpression=_ACTUALIZACION,
                ExpressionAttributeNames={"#v": "version"},
                ExpressionAttributeValues={
                    ":si": {"BOOL": True},
                    ":dia": {"N": str(dia_del_mes)},
                    ":mes": {"S": str(mes)},
                    ":fecha": {"S": fecha.isoformat()},
                    ":correlacion": {"S": correlation_id},
                    ":ahora": {"S": instante_a_texto(self._reloj())},
                    ":hasta": {"S": instante_a_texto(creado_hasta)},
                    ":uno": {"N": "1"},
                },
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise
        return True


def _candidato(clave: str) -> Candidato:
    """`USER#<usuario>#<id>` → Candidato. Ni el usuario ni el id llevan `#`."""
    partes = clave.removeprefix(_PREFIJO_GSI1SK).split("#")
    if not clave.startswith(_PREFIJO_GSI1SK) or len(partes) != 2 or not all(partes):
        raise CandidatoCorrupto("GSI1SK sin la forma USER#<usuario>#<id>.")
    return Candidato(usuario_id=partes[0], id=partes[1])
