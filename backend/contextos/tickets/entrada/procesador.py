"""Handler de `finanzas-procesador-tickets` (disparador: cola SQS con las notificaciones de S3,
ADR 0025).

Por qué una cola entre S3 y la Lambda: el mapeo de la cola tiene `MaximumConcurrency = 2`, así
que nunca hay más de dos llamadas a Bedrock a la vez sin reservar concurrencia (la cuenta no lo
permite, decisión D1 de la etapa 8). Es la protección de coste junto al cupo diario.

Solo traduce: cada mensaje lleva una notificación de S3 con la clave (`<sub>/<idTicket>.jpg`) →
caso de uso. Una clave con otra forma se ignora (no la ha fijado una presigned POST nuestra), y
también el mensaje de prueba que S3 manda al configurar la notificación. Devuelve los mensajes
que fallan en `batchItemFailures`: SQS reintenta solo esos y, tras varios intentos, los manda a
la cola de fallidos. Repetirlo es seguro (ver `ProcesarFoto`).

Logs: el id del ticket como `correlation_id`. Nunca la foto, los datos leídos ni el `sub`.
"""

from __future__ import annotations

import json
from functools import cache
from typing import Any
from urllib.parse import unquote_plus

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.errores_en_logs import resumen_del_error
from contextos.tickets.aplicacion.clave_de_foto import leer_clave
from contextos.tickets.aplicacion.procesar_foto import ProcesarFoto
from contextos.tickets.entrada.dependencias import procesar_foto_desde_entorno
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="procesador-tickets")
tracer = trazador("procesador-tickets")
metrics = Metrics(service="procesador-tickets")


@cache
def _caso_de_uso() -> ProcesarFoto:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return procesar_foto_desde_entorno()


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    fallidos: list[dict[str, str]] = []
    for registro in event.get("Records", []):
        id_mensaje = str(registro.get("messageId"))
        if not _procesar_mensaje(registro, id_mensaje):
            fallidos.append({"itemIdentifier": id_mensaje})
    return {"batchItemFailures": fallidos}


def _procesar_mensaje(registro: dict[str, Any], id_mensaje: str) -> bool:
    """True si el mensaje queda resuelto (procesado, repetido o ignorado a propósito)."""
    try:
        notificacion = json.loads(registro.get("body") or "")
    except json.JSONDecodeError:
        logger.warning("Mensaje que no es JSON: se ignora", idMensaje=id_mensaje)
        return True
    if not isinstance(notificacion, dict) or notificacion.get("Event") == "s3:TestEvent":
        logger.info("Mensaje sin fotos: se ignora", idMensaje=id_mensaje)
        return True
    for objeto in notificacion.get("Records", []):
        # S3 entrega la clave codificada como en una URL (los espacios, como "+").
        clave = unquote_plus(str(objeto.get("s3", {}).get("object", {}).get("key", "")))
        partes = leer_clave(clave)
        if partes is None:
            logger.warning("Objeto con una clave inesperada: se ignora", idMensaje=id_mensaje)
            continue
        usuario, id_ticket = partes
        logger.set_correlation_id(id_ticket)
        try:
            leida = _caso_de_uso().ejecutar(usuario, id_ticket)
        except Exception as error:
            logger.error(
                "Error al procesar la foto",
                extra={"idMensaje": id_mensaje, **resumen_del_error(error)},
            )
            return False
        if leida:
            metrics.add_metric(name="TicketsProcesados", unit=MetricUnit.Count, value=1)
        logger.info("Foto de ticket", leida=leida)
    return True
