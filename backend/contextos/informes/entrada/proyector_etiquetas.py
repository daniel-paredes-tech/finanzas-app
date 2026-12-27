"""Handler de `finanzas-proyector-etiquetas` (disparador: EventBridge, ADR 0017).

Como `proyector_resumen.py`: solo traduce el evento y llama al caso de uso. Si falla, la
excepción sale y EventBridge/Lambda reintentan. Nunca se registran etiquetas ni importes.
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

from contextos.informes.aplicacion.actualizar_indice_de_etiquetas import (
    ActualizarIndiceDeEtiquetas,
)
from contextos.informes.entrada.dependencias import (
    actualizar_indice_de_etiquetas,
    cliente_dynamodb,
    variable,
)
from contextos.informes.entrada.eventos_de_transaccion import (
    EventoNoValido,
    id_evento_para_log,
    leer_cambio,
)
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="proyector-etiquetas")
tracer = trazador("proyector-etiquetas")
metrics = Metrics(service="proyector-etiquetas")


@cache
def _caso_de_uso() -> ActualizarIndiceDeEtiquetas:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return actualizar_indice_de_etiquetas(cliente_dynamodb(), variable("TABLA_DATOS"))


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
    metrics.add_metric(name="EventosIndexados", unit=MetricUnit.Count, value=1)
    logger.info("Evento indexado", tipo=type(cambio).__name__, idEvento=id_evento)
