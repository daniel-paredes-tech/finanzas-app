"""Handler de `finanzas-proyector-resumen` (disparador: EventBridge, ADR 0017).

Solo traduce: evento → `CambioDeTransaccion` → caso de uso. Si algo falla, la excepción sale:
EventBridge invoca de forma asíncrona, Lambda reintenta y, al final, el evento va a la cola de
fallidos. Repetirlo es seguro (proyección idempotente).

El `correlation_id` de los logs es el del evento (`detail.correlationId`): el mismo que la
petición HTTP que lo provocó (CLAUDE.md 3.6). Nunca se registran importes ni categorías.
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

from contextos.informes.aplicacion.proyectar_transaccion import ProyectarTransaccion
from contextos.informes.entrada.dependencias import (
    cliente_dynamodb,
    proyectar_transaccion,
    variable,
)
from contextos.informes.entrada.eventos_de_transaccion import (
    EventoNoValido,
    id_evento_para_log,
    leer_cambio,
)
from plataforma.trazas.entrada.trazador import trazador

# service fijo y distinto por Lambda: comparten paquete y sesión de pytest (ADR 0012).
logger = Logger(service="proyector-resumen")
tracer = trazador("proyector-resumen")
metrics = Metrics(service="proyector-resumen")


@cache
def _caso_de_uso() -> ProyectarTransaccion:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return proyectar_transaccion(
        cliente_dynamodb(), variable("TABLA_DATOS"), correlacion=logger.get_correlation_id
    )


@logger.inject_lambda_context(correlation_id_path="detail.correlationId", log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    id_evento = id_evento_para_log(event)
    try:
        usuario, cambio = leer_cambio(event)
    except EventoNoValido as error:
        logger.warning("Evento no válido", motivo=str(error), idEvento=id_evento)
        raise
    _caso_de_uso().ejecutar(usuario, cambio)
    metrics.add_metric(name="EventosProyectados", unit=MetricUnit.Count, value=1)
    logger.info("Evento proyectado", tipo=type(cambio).__name__, idEvento=id_evento)
