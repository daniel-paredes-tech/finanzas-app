"""Handler de `finanzas-ejecutor-recurrentes` (disparador: EventBridge Scheduler, ADR 0023).

Solo traduce: decide "hoy" y llama al caso de uso.
- Desde el Scheduler (cada día a las 06:00, Europe/Madrid), `{"programadoPara": "<instante>"}`
  con la hora **programada** (`<aws.scheduler.scheduled-time>`), no la de la ejecución: un
  reintento que llegue pasada la medianoche procesa el día que tocaba (decisión D5).
- Sin campos, la fecha peninsular de ahora.
- En una invocación manual (pruebas, o para recuperar un día perdido), `{"hoy": "YYYY-MM-DD"}`
  fija la fecha. Solo pueden invocarla el Scheduler (su rol) y el administrador: ninguna ruta
  de la API llega aquí. Aun así, una fecha no puede generar un mes anterior al ya generado
  (la marca solo avanza) ni más de un movimiento por recurrente y mes.

Si algo falla, la excepción sale: el Scheduler reintenta (y al final, su cola de fallidos), y
repetir es seguro (marca condicional). El `correlation_id` es el id de la invocación, y viaja
a cada `TransaccionSolicitada` (CLAUDE.md 3.6). Nunca se registran nombres ni importes.
"""

from __future__ import annotations

from datetime import date, datetime
from functools import cache
from typing import Any

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics, Tracer
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.hora_peninsular import fecha_peninsular
from contextos.recurrentes.aplicacion.generar_recurrentes_del_dia import (
    GenerarRecurrentesDelDia,
)
from contextos.recurrentes.entrada.dependencias import generar_desde_entorno
from contextos.recurrentes.infraestructura.reloj_sistema import hoy_peninsular

# service fijo y distinto por Lambda: comparten paquete y sesión de pytest (ADR 0012).
logger = Logger(service="ejecutor-recurrentes")
tracer = Tracer(service="ejecutor-recurrentes")
metrics = Metrics(service="ejecutor-recurrentes")


class InvocacionNoValida(ValueError):
    """La invocación manual trae campos que no se entienden."""


@cache
def _caso_de_uso() -> GenerarRecurrentesDelDia:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return generar_desde_entorno()


def hoy_de_la_invocacion(evento: object) -> date:
    """La fecha que toca: de `programadoPara` (Scheduler), de `hoy` (manual) o la de ahora."""
    if not evento:
        return hoy_peninsular()
    if (
        not isinstance(evento, dict)
        or len(evento) != 1
        or not isinstance(valor := next(iter(evento.values())), str)
    ):
        raise InvocacionNoValida('Se admite {"programadoPara": "<instante>"} o {"hoy": "<fecha>"}.')
    if "programadoPara" in evento:
        try:
            instante = datetime.fromisoformat(valor)
            return fecha_peninsular(instante)
        except ValueError:
            raise InvocacionNoValida("programadoPara debe ser un instante con zona.") from None
    if "hoy" in evento:
        try:
            return date.fromisoformat(valor)
        except ValueError:
            raise InvocacionNoValida("hoy debe ser una fecha YYYY-MM-DD.") from None
    raise InvocacionNoValida('Se admite {"programadoPara": "<instante>"} o {"hoy": "<fecha>"}.')


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: Any, context: LambdaContext) -> dict[str, Any]:
    hoy = hoy_de_la_invocacion(event)
    correlation_id = f"recurrentes-{context.aws_request_id}"
    logger.set_correlation_id(correlation_id)
    resultado = _caso_de_uso().ejecutar(hoy, correlation_id)
    if resultado.generados:
        metrics.add_metric(
            name="RecurrentesGenerados", unit=MetricUnit.Count, value=resultado.generados
        )
    logger.info(
        "Recurrentes del día",
        hoy=hoy.isoformat(),
        candidatos=resultado.candidatos,
        generados=resultado.generados,
    )
    return {
        "hoy": hoy.isoformat(),
        "candidatos": resultado.candidatos,
        "generados": resultado.generados,
    }
