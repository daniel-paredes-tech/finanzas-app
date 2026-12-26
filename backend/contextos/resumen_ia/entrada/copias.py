"""Handler de `finanzas-copia-resumen-ia` (disparador: EventBridge, ADR 0016 y 0026).

Solo traduce: `ResumenMensualRecalculado` → cifras del mes → caso de uso. Si algo falla, la
excepción sale: EventBridge invoca de forma asíncrona, Lambda reintenta y, al final, el evento
va a la cola de fallidos. Repetirlo es seguro: la copia solo cambia con una versión mayor.

El `correlation_id` de los logs es el del evento. Nunca se registran importes ni el usuario.
"""

from __future__ import annotations

from functools import cache
from typing import Any

import boto3
import botocore
from aws_lambda_powertools import Logger
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.utilities.typing import LambdaContext

from contextos.resumen_ia.aplicacion.guardar_copia_del_resumen import GuardarCopiaDelResumen
from contextos.resumen_ia.entrada.dependencias import guardar_copia_desde_entorno
from contextos.resumen_ia.entrada.eventos_de_resumen import EventoNoValido, leer_resumen
from plataforma.trazas.entrada.trazador import trazador

# service fijo y distinto por Lambda: comparten paquete y sesión de pytest (ADR 0012).
logger = Logger(service="copia-resumen-ia")
tracer = trazador("copia-resumen-ia")


@cache
def _caso_de_uso() -> GuardarCopiaDelResumen:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return guardar_copia_desde_entorno()


@logger.inject_lambda_context(correlation_id_path="detail.correlationId", log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    id_evento = event.get("id") if isinstance(event.get("id"), str) else None
    try:
        usuario, version, cifras = leer_resumen(event)
    except EventoNoValido as error:
        logger.warning("Evento no válido", motivo=str(error), idEvento=id_evento)
        raise
    guardada = _caso_de_uso().ejecutar(usuario, cifras, version)
    logger.info("Copia del resumen", guardada=guardada, mes=str(cifras.mes), idEvento=id_evento)
