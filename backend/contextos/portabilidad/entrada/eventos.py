"""Handler de `finanzas-portabilidad-eventos` (disparador: EventBridge, plan 3.5).

Solo traduce: `ImportacionConfirmada` → pedir las transacciones de la importación (outbox
`PORTSOLTX#`, a 10 por segundo, hasta unos 8 minutos con 5.000) y, si ya están los resultados de
las otras tres partes, completarla. Un evento que no cumple el contrato se descarta con un
aviso. Si algo falla, la excepción sale: Lambda reintenta y, al final, el evento va a
`finanzas-portabilidad-fallidos`. Repetirlo es seguro.

Logs: el id de la importación como `correlation_id`. Nunca el `sub` ni las transacciones.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import cache
from typing import Any

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.ids import es_sub, es_uuid_v4
from contextos.portabilidad.entrada.dependencias import (
    CasosDeEventos,
    casos_de_eventos_desde_entorno,
)
from plataforma.trazas.entrada.trazador import trazador

FUENTE = "finanzas.portabilidad"
VERSIONES_ACEPTADAS = frozenset({1})

logger = Logger(service="portabilidad-eventos")
tracer = trazador("portabilidad-eventos")
metrics = Metrics(service="portabilidad-eventos")


@cache
def _casos() -> CasosDeEventos:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return casos_de_eventos_desde_entorno()


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    leido = leer_importacion_confirmada(event)
    if leido is None:
        logger.warning("Evento que no es una ImportacionConfirmada válida: se descarta")
        return
    usuario, id_importacion = leido
    logger.set_correlation_id(id_importacion)
    casos = _casos()
    resultado = casos.pedir.ejecutar(usuario, id_importacion)
    casos.completar.ejecutar(usuario, id_importacion)
    metrics.add_metric(
        name="TransaccionesPedidasPorPortabilidad", unit=MetricUnit.Count, value=resultado.pedidas
    )
    logger.info("Transacciones pedidas", pedidas=resultado.pedidas, yaPedidas=resultado.ya_pedidas)


def leer_importacion_confirmada(evento: Mapping[str, Any]) -> tuple[str, str] | None:
    """(usuario, id de la importación), o None si el evento no cumple el contrato."""
    detalle = evento.get("detail")
    if (
        evento.get("source") != FUENTE
        or evento.get("detail-type") != "ImportacionConfirmada"
        or not isinstance(detalle, Mapping)
        or type(detalle.get("version")) is not int
        or detalle.get("version") not in VERSIONES_ACEPTADAS
    ):
        return None
    usuario = detalle.get("usuarioId")
    importacion = detalle.get("importacion")
    id_ = importacion.get("id") if isinstance(importacion, Mapping) else None
    if not es_sub(usuario) or not isinstance(id_, str) or not es_uuid_v4(id_):
        return None
    return usuario, id_
