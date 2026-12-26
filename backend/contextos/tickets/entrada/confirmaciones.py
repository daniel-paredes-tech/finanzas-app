"""Handler de `finanzas-tickets-eventos` (disparador: EventBridge, ADR 0024).

Solo traduce: `TransaccionRegistrada` con `origen = TICKET` → `MarcarConfirmado`. Si algo
falla, la excepción sale: EventBridge invoca de forma asíncrona, Lambda reintenta y, al final,
el evento va a la cola de fallidos. Repetirlo es seguro (confirmar un ticket confirmado no hace
nada).

El `correlation_id` de los logs es el del evento (`detail.correlationId`), el de la petición
HTTP que lo provocó (CLAUDE.md 3.6). Nunca se registran importes ni ids de ticket.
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

from contextos.tickets.aplicacion.marcar_confirmado import MarcarConfirmado
from contextos.tickets.entrada.dependencias import marcar_confirmado_desde_entorno
from contextos.tickets.entrada.eventos_de_transaccion import EventoNoValido, leer_confirmacion
from plataforma.trazas.entrada.trazador import trazador

# service fijo y distinto por Lambda: comparten paquete y sesión de pytest (ADR 0012).
logger = Logger(service="tickets-eventos")
tracer = trazador("tickets-eventos")
metrics = Metrics(service="tickets-eventos")


@cache
def _caso_de_uso() -> MarcarConfirmado:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return marcar_confirmado_desde_entorno()


@logger.inject_lambda_context(correlation_id_path="detail.correlationId", log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    id_evento = event.get("id") if isinstance(event.get("id"), str) else None
    try:
        leido = leer_confirmacion(event)
    except EventoNoValido as error:
        logger.warning("Evento no válido", motivo=str(error), idEvento=id_evento)
        raise
    if leido is None:
        logger.info("Transacción sin ticket", idEvento=id_evento)
        return
    usuario, id_ticket = leido
    confirmado = _caso_de_uso().ejecutar(usuario, id_ticket)
    if confirmado:
        metrics.add_metric(name="TicketsConfirmados", unit=MetricUnit.Count, value=1)
    logger.info("Confirmación de ticket", confirmado=confirmado, idEvento=id_evento)
