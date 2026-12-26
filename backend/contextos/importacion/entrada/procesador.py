"""Handler de `finanzas-procesador-importacion` (disparador: notificación de S3, ADR 0020).

Solo traduce: la clave del objeto subido (`<sub>/<idImportacion>.csv`) → caso de uso. Una clave
con otra forma se ignora (no la ha fijado una presigned POST nuestra). Si algo falla, la
excepción sale: S3 invoca de forma asíncrona, Lambda reintenta y, al final, el evento va a la
cola de fallidos de importacion. Repetirlo es seguro (ver `ProcesarArchivo`).

Logs: el id de la importación como `correlation_id` (el mismo que llevan sus solicitudes). Nunca
el contenido del CSV, ni el `sub`.
"""

from __future__ import annotations

from functools import cache
from typing import Any
from urllib.parse import unquote_plus

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from contextos.importacion.aplicacion.clave_de_archivo import leer_clave
from contextos.importacion.aplicacion.procesar_archivo import ProcesarArchivo
from contextos.importacion.entrada.dependencias import procesar_archivo_desde_entorno
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="procesador-importacion")
tracer = trazador("procesador-importacion")
metrics = Metrics(service="procesador-importacion")


@cache
def _caso_de_uso() -> ProcesarArchivo:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return procesar_archivo_desde_entorno()


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    for registro in event.get("Records", []):
        # S3 entrega la clave codificada como en una URL (los espacios, como "+").
        clave = unquote_plus(str(registro.get("s3", {}).get("object", {}).get("key", "")))
        partes = leer_clave(clave)
        if partes is None:
            logger.warning("Objeto con una clave inesperada: se ignora")
            continue
        # El etag identifica esta versión del objeto: si se vuelve a subir, cambia (S-B1).
        etag = registro.get("s3", {}).get("object", {}).get("eTag")
        if not isinstance(etag, str) or not etag:
            logger.warning("Objeto sin etag en el evento: se ignora")
            continue
        usuario, id_importacion = partes
        logger.set_correlation_id(id_importacion)
        procesada = _caso_de_uso().ejecutar(usuario, id_importacion, etag)
        if procesada:
            metrics.add_metric(name="ImportacionesProcesadas", unit=MetricUnit.Count, value=1)
        logger.info("Archivo de importación", procesada=procesada)
