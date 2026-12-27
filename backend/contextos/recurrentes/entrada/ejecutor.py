"""Handler de `finanzas-ejecutor-recurrentes` (disparador: EventBridge Scheduler, ADR 0023).

Solo traduce: pasa la entrada a `dominio/calendario.py`, que decide "hoy" (H-06), y llama al
caso de uso.
- Desde el Scheduler (cada día a las 06:00, Europe/Madrid), `{"programadoPara": "<instante>"}`
  con la hora **programada** (`<aws.scheduler.scheduled-time>`), no la de la ejecución: un
  reintento que llegue pasada la medianoche procesa el día que tocaba (decisión D5).
- Sin campos, la fecha peninsular de ahora.
- En una invocación manual (pruebas, o para recuperar un día perdido), `{"hoy": "YYYY-MM-DD"}`
  fija la fecha, nunca posterior a hoy. Solo pueden invocarla el Scheduler (su rol) y el
  administrador: ninguna ruta de la API llega aquí. Aun así, una fecha no puede generar un mes
  anterior al ya generado (la marca solo avanza), ni más de un movimiento por recurrente y mes,
  ni un recurrente creado después de ese día (revisión de seguridad de la etapa 7, R1).

Si algo falla, la excepción sale. El Scheduler invoca de forma **asíncrona**, así que hay dos
niveles de reintento (revisión de arquitectura de la etapa 7, B1):
- los del Scheduler (185 en 24 h) cubren solo la **entrega** (permisos, throttling);
- los fallos **de la función** los reintenta Lambda (2 veces) y, al agotarse, el destino
  `OnFailure` deja el evento en `finanzas-ejecutor-recurrentes-fallidos`, la misma cola que la
  DLQ del Scheduler. Repetir es seguro (marca condicional) y, con `programadoPara`, el reintento
  procesa el día que tocaba. El `correlation_id` es el id de la invocación, y viaja
a cada `TransaccionSolicitada` (CLAUDE.md 3.6). Nunca se registran nombres ni importes.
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

from contextos.recurrentes.aplicacion.generar_recurrentes_del_dia import (
    GenerarRecurrentesDelDia,
)
from contextos.recurrentes.dominio.calendario import (
    InvocacionNoValida as InvocacionNoValida,  # reexportado para quien lo capture
)
from contextos.recurrentes.dominio.calendario import (
    dia_de_la_invocacion as dia_de_la_invocacion,  # reexportado: el test comprueba que delega
)
from contextos.recurrentes.entrada.dependencias import generar_desde_entorno
from plataforma.trazas.entrada.trazador import trazador

# service fijo y distinto por Lambda: comparten paquete y sesión de pytest (ADR 0012).
logger = Logger(service="ejecutor-recurrentes")
tracer = trazador("ejecutor-recurrentes")
metrics = Metrics(service="ejecutor-recurrentes")


@cache
def _caso_de_uso() -> GenerarRecurrentesDelDia:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return generar_desde_entorno()


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: Any, context: LambdaContext) -> dict[str, Any]:
    dia = dia_de_la_invocacion(event)
    hoy = dia.hoy
    correlation_id = f"recurrentes-{context.aws_request_id}"
    logger.set_correlation_id(correlation_id)
    resultado = _caso_de_uso().ejecutar(hoy, correlation_id, dia.creado_hasta)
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
