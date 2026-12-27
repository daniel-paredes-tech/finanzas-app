"""Handler de `finanzas-proyector-huellas-importacion` (disparador: EventBridge, ADR 0020 E8).

Solo traduce: evento → cambio de huella → caso de uso. Si algo falla, la excepción sale:
EventBridge invoca de forma asíncrona, Lambda reintenta y, al final, el evento va a la cola de
fallidos de importacion. Repetirlo es seguro (escrituras condicionales por `versionTx`).
Nunca se registran importes ni fechas.
"""

from __future__ import annotations

from functools import cache
from typing import Any

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from contextos.importacion.aplicacion.proyectar_huella import ProyectarHuella
from contextos.importacion.entrada.dependencias import proyectar_huella_desde_entorno
from contextos.importacion.entrada.eventos_de_transaccion import EventoNoValido, leer_cambio
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="proyector-huellas-importacion")
tracer = trazador("proyector-huellas-importacion")
metrics = Metrics(service="proyector-huellas-importacion")


@cache
def _caso_de_uso() -> ProyectarHuella:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return proyectar_huella_desde_entorno()


@logger.inject_lambda_context(correlation_id_path="detail.correlationId", log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    id_evento = event.get("id") if isinstance(event.get("id"), str) else None
    try:
        leido = leer_cambio(event)
    except EventoNoValido as error:
        logger.warning("Evento no válido", motivo=str(error), idEvento=id_evento)
        raise
    if leido is None:
        logger.info("Transacción importada: sin huella", idEvento=id_evento)
        return
    usuario, cambio = leido
    _caso_de_uso().ejecutar(usuario, cambio)
    metrics.add_metric(name="HuellasProyectadas", unit=MetricUnit.Count, value=1)
    logger.info("Huella proyectada", tipo=type(cambio).__name__, idEvento=id_evento)
