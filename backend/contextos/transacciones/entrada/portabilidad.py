"""Handler de `finanzas-transacciones-portabilidad` (disparador: EventBridge, mejora 05).

Solo traduce: `ExportacionSolicitada` → escribir la parte de transacciones. Las transacciones
importadas no pasan por aquí: llegan con `TransaccionSolicitada` (ADR 0005, enmienda). Un evento
que no cumple el contrato se descarta con un aviso. Si algo falla, la excepción sale: Lambda
reintenta y, al final, el evento va a su cola de fallidos. Repetirlo reescribe la misma parte.

Logs: el id de la exportación como `correlation_id`; nunca el `sub` ni datos.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import cache
from typing import Any

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.ids import es_sub, es_uuid_v4
from contextos.transacciones.aplicacion.exportar_transacciones import ExportarTransacciones
from contextos.transacciones.entrada.dependencias import exportar_desde_entorno
from plataforma.trazas.entrada.trazador import trazador

CONTEXTO = "transacciones"
FUENTE = "finanzas.portabilidad"

logger = Logger(service="transacciones-portabilidad")
tracer = trazador("transacciones-portabilidad")
metrics = Metrics(service="transacciones-portabilidad")


@cache
def _caso_de_uso() -> ExportarTransacciones:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return exportar_desde_entorno()


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    leido = leer_exportacion_solicitada(event)
    if leido is None:
        logger.warning("Evento de portabilidad no válido o de otra parte: se descarta")
        return
    usuario, id_ = leido
    logger.set_correlation_id(id_)
    exportadas = _caso_de_uso().ejecutar(usuario, id_)
    logger.info("Parte de transacciones escrita", transacciones=exportadas)


def leer_exportacion_solicitada(evento: Mapping[str, Any]) -> tuple[str, str] | None:
    """(usuario, id de la exportación), o None si no cumple el contrato o no pide esta parte."""
    detalle = evento.get("detail")
    if (
        evento.get("source") != FUENTE
        or evento.get("detail-type") != "ExportacionSolicitada"
        or not isinstance(detalle, Mapping)
        or type(detalle.get("version")) is not int
        or detalle["version"] != 1
    ):
        return None
    cuerpo = detalle.get("exportacion")
    usuario = detalle.get("usuarioId")
    if not isinstance(cuerpo, Mapping) or not es_sub(usuario):
        return None
    id_ = cuerpo.get("id")
    partes = cuerpo.get("partes")
    if not isinstance(id_, str) or not es_uuid_v4(id_) or not isinstance(partes, list):
        return None
    return (usuario, id_) if CONTEXTO in partes else None
