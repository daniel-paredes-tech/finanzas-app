"""Adaptador: el outbox de las transacciones que pide una importación (`PORTSOLTX#<idTx>`).

Formato (schemaVersion 1): tipoEntidad = SolicitudTransaccionPortabilidad, idImportacion,
solicitud (la transacción del archivo, con su nota, su origen y su origenId), creadoEn,
actualizadoEn, correlationId (el id de la importación) y expiraEn (30 días). Lo que impide
duplicar es la guarda `TXID#` de transacciones: este ítem no necesita ser permanente.

`attribute_not_exists` con `ReturnValuesOnConditionCheckFailure = ALL_OLD`: si ya existe, el
ítem devuelto dice si es de esta importación (un reintento) o de otra, sin otra lectura.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from contextos.portabilidad.aplicacion.repositorio_solicitudes import ResultadoDeRegistro
from contextos.portabilidad.infraestructura.dynamo import (
    CONDICION_FALLIDA,
    codigo,
    escribir,
    instante,
    leer,
    pk,
)
from contextos.portabilidad.infraestructura.esquemas import SOLICITUD

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

PREFIJO = "PORTSOLTX#"
DIAS_DE_VIDA = 30


class RepositorioDeSolicitudesDynamoDB:
    def __init__(self, cliente: DynamoDBClient, nombre_tabla: str) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla

    def registrar(
        self, usuario_id: str, solicitud: dict[str, Any], id_importacion: str, ahora: datetime
    ) -> ResultadoDeRegistro:
        momento = instante(ahora)
        item = {
            "PK": pk(usuario_id),
            "SK": f"{PREFIJO}{solicitud['id']}",
            "tipoEntidad": SOLICITUD.tipo_entidad,
            "schemaVersion": SOLICITUD.version_actual,
            "idImportacion": id_importacion,
            "solicitud": solicitud,
            "creadoEn": momento,
            "actualizadoEn": momento,
            "correlationId": id_importacion,
            "expiraEn": int((ahora + timedelta(days=DIAS_DE_VIDA)).timestamp()),
        }
        try:
            self._cliente.put_item(
                TableName=self._tabla,
                Item=escribir(item),
                ConditionExpression="attribute_not_exists(PK)",
                ReturnValuesOnConditionCheckFailure="ALL_OLD",
            )
        except ClientError as error:
            if codigo(error) != CONDICION_FALLIDA:
                raise
            crudo: Any = error.response.get("Item")
            anterior = leer(crudo or {})
            if anterior.get("idImportacion") == id_importacion:
                return ResultadoDeRegistro.YA_DE_ESTA_IMPORTACION
            return ResultadoDeRegistro.YA_PEDIDA_ANTES
        return ResultadoDeRegistro.NUEVA
