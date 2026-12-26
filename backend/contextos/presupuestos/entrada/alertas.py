"""Handler de `finanzas-alertas-presupuesto` (disparador: EventBridge, ADR 0016 y 0022).

Solo traduce: `ResumenMensualRecalculado` → resumen recibido → caso de uso. Si algo falla, la
excepción sale: EventBridge invoca de forma asíncrona, Lambda reintenta y, al final, el evento
va a la cola de fallidos. Repetirlo es seguro: la marca condicional impide un segundo email.

El `correlation_id` de los logs es el del evento. Nunca se registran importes ni categorías.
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

from contextos.presupuestos.aplicacion.avisar_presupuestos_superados import (
    AvisarPresupuestosSuperados,
)
from contextos.presupuestos.entrada.dependencias import avisar_desde_entorno
from contextos.presupuestos.entrada.eventos_de_resumen import EventoNoValido, leer_resumen
from plataforma.trazas.entrada.trazador import trazador

# service fijo y distinto por Lambda: comparten paquete y sesión de pytest (ADR 0012).
logger = Logger(service="alertas-presupuesto")
tracer = trazador("alertas-presupuesto")
metrics = Metrics(service="alertas-presupuesto")


@cache
def _caso_de_uso() -> AvisarPresupuestosSuperados:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return avisar_desde_entorno()


@logger.inject_lambda_context(correlation_id_path="detail.correlationId", log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    id_evento = event.get("id") if isinstance(event.get("id"), str) else None
    try:
        usuario, resumen = leer_resumen(event)
    except EventoNoValido as error:
        logger.warning("Evento no válido", motivo=str(error), idEvento=id_evento)
        raise
    enviados = _caso_de_uso().ejecutar(usuario, resumen)
    if enviados:
        metrics.add_metric(
            name="AvisosDePresupuestoEnviados", unit=MetricUnit.Count, value=enviados
        )
    logger.info("Resumen evaluado", avisosEnviados=enviados, idEvento=id_evento)
