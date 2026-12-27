"""Handler de `finanzas-contador-usos-plantillas` (disparador: EventBridge, ADR 0018).

Solo traduce: evento → uso de plantilla → caso de uso. Si algo falla, la excepción sale:
EventBridge invoca de forma asíncrona, Lambda reintenta y, al final, el evento va a la cola de
fallidos. Repetirlo es seguro (marca condicional y contador recalculado).

El `correlation_id` de los logs es el del evento (`detail.correlationId`), el de la petición
HTTP que lo provocó (CLAUDE.md 3.6). Nunca se registran importes ni ids de plantilla.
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

from contextos.plantillas.aplicacion.actualizar_usos_de_plantilla import ActualizarUsosDePlantilla
from contextos.plantillas.entrada.dependencias import actualizar_usos_desde_entorno
from contextos.plantillas.entrada.eventos_de_uso import EventoNoValido, leer_uso
from plataforma.trazas.entrada.trazador import trazador

# service fijo y distinto por Lambda: comparten paquete y sesión de pytest (ADR 0012).
logger = Logger(service="contador-usos-plantillas")
tracer = trazador("contador-usos-plantillas")
metrics = Metrics(service="contador-usos-plantillas")


@cache
def _caso_de_uso() -> ActualizarUsosDePlantilla:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return actualizar_usos_desde_entorno()


@logger.inject_lambda_context(correlation_id_path="detail.correlationId", log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    id_evento = event.get("id") if isinstance(event.get("id"), str) else None
    try:
        leido = leer_uso(event)
    except EventoNoValido as error:
        logger.warning("Evento no válido", motivo=str(error), idEvento=id_evento)
        raise
    if leido is None:
        logger.info("Evento sin uso de plantilla", idEvento=id_evento)
        return
    usuario, cambio = leido
    escrito = _caso_de_uso().ejecutar(usuario, cambio)
    metrics.add_metric(name="UsosDePlantillaActualizados", unit=MetricUnit.Count, value=1)
    logger.info(
        "Uso de plantilla aplicado",
        tipo=type(cambio).__name__,
        contadorEscrito=escrito,
        idEvento=id_evento,
    )
