"""Handler de `finanzas-ejecutor-recurrentes` (disparador: EventBridge Scheduler, ADR 0023).

Solo traduce: decide "hoy" y llama al caso de uso.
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

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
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


@dataclass(frozen=True, slots=True)
class Dia:
    """El día que se procesa (fecha peninsular) y el instante hasta el que cuenta un recurrente:
    uno creado después no se genera ese día (revisión de seguridad de la etapa 7, R1)."""

    hoy: date
    creado_hasta: datetime


def dia_de_la_invocacion(evento: object, ahora: datetime | None = None) -> Dia:
    """De `programadoPara` (Scheduler), de `hoy` (manual) o de ahora (sin campos).

    - `programadoPara`: su fecha peninsular, y cuentan los creados hasta ese instante.
    - `hoy`: cuentan los creados hasta el final de ese día (UTC). Nunca posterior a hoy: una
      fecha futura por error dejaría marcado un mes que aún no ha llegado.
    """
    ahora = ahora or datetime.now(UTC)
    if not evento:
        return Dia(fecha_peninsular(ahora), ahora)
    if (
        not isinstance(evento, dict)
        or len(evento) != 1
        or not isinstance(valor := next(iter(evento.values())), str)
    ):
        raise InvocacionNoValida(_ADMITIDO)
    if "programadoPara" in evento:
        try:
            instante = datetime.fromisoformat(valor)
            return Dia(fecha_peninsular(instante), instante.astimezone(UTC))
        except ValueError:
            raise InvocacionNoValida("programadoPara debe ser un instante con zona.") from None
    if "hoy" in evento:
        try:
            hoy = date.fromisoformat(valor)
        except ValueError:
            raise InvocacionNoValida("hoy debe ser una fecha YYYY-MM-DD.") from None
        if hoy > fecha_peninsular(ahora):
            raise InvocacionNoValida("hoy no puede ser posterior a la fecha de hoy.")
        return Dia(hoy, datetime.combine(hoy, time(23, 59, 59), tzinfo=UTC))
    raise InvocacionNoValida(_ADMITIDO)


_ADMITIDO = 'Se admite {"programadoPara": "<instante>"} o {"hoy": "<fecha>"}.'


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
