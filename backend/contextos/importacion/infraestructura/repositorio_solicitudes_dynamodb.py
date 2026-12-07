"""Adaptador: las solicitudes de transacción (`SOLICITUDTX#<idTx>`), el outbox (ADR 0020).

Formato (schemaVersion 1): tipoEntidad = SolicitudTransaccion, idImportacion, creadaEn,
correlationId (el id de la importación: así se sigue una importación por los logs) y
`solicitud`, ya con la forma de `TransaccionSolicitada.v1#/$defs/Solicitud`. Su `INSERT` lo
traduce `publicacion/traductor.py` (el publicador lo filtra por su `tipoEntidad`).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from contextos.importacion.aplicacion.repositorio_solicitudes import ResultadoDeRegistro
from contextos.importacion.dominio.solicitud import SolicitudDeTransaccion
from contextos.importacion.infraestructura.dynamo import (
    CONDICION_FALLIDA,
    codigo,
    escribir,
    instante,
    leer,
    pk,
)
from contextos.importacion.infraestructura.esquemas import SOLICITUD, actualizar

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

PREFIJO = "SOLICITUDTX#"
TIPO_ENTIDAD = SOLICITUD.tipo_entidad


class RepositorioDeSolicitudesDynamoDB:
    def __init__(self, cliente: DynamoDBClient, nombre_tabla: str) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla

    def registrar(
        self, usuario_id: str, solicitud: SolicitudDeTransaccion, ahora: datetime
    ) -> ResultadoDeRegistro:
        item = {
            "PK": pk(usuario_id),
            "SK": f"{PREFIJO}{solicitud.id}",
            "tipoEntidad": TIPO_ENTIDAD,
            "schemaVersion": SOLICITUD.version_actual,
            "idImportacion": solicitud.origen_id,
            "correlationId": solicitud.origen_id,
            "creadaEn": instante(ahora),
            "solicitud": solicitud_a_evento(solicitud),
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
            crudo = error.response.get("Item")
            # Lo que ya había pasa por los upcasters: puede ser de una versión anterior.
            anterior = actualizar(SOLICITUD, leer(crudo)) if isinstance(crudo, dict) else {}
            if anterior.get("idImportacion") == solicitud.origen_id:
                return ResultadoDeRegistro.YA_DE_ESTA_IMPORTACION
            return ResultadoDeRegistro.YA_IMPORTADA_ANTES
        return ResultadoDeRegistro.NUEVA


def solicitud_a_evento(solicitud: SolicitudDeTransaccion) -> dict[str, Any]:
    """La solicitud tal como viaja en `TransaccionSolicitada` (con `nota`, ADR 0020 E5)."""
    datos: dict[str, Any] = {
        "id": solicitud.id,
        "fecha": solicitud.fecha.isoformat(),
        "tipo": solicitud.tipo,
        "importeCentimos": solicitud.importe_centimos,
        "moneda": "EUR",
        "categoria": solicitud.categoria,
        "metodoPago": solicitud.metodo_pago,
        "etiquetas": [],
        "origen": solicitud.origen,
        "origenId": solicitud.origen_id,
        "nota": solicitud.nota,
    }
    if solicitud.naturaleza_gasto is not None:
        datos["naturalezaGasto"] = solicitud.naturaleza_gasto
    return datos
