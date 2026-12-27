"""Handler de `finanzas-generador-resumen-ia` (disparador: EventBridge Scheduler, ADR 0026).

Solo traduce: `{"programadoPara": ...}` (el Scheduler), `{"mes": "YYYY-MM"}` o `{}` → caso
de uso → recuentos. Si alguna persona no recibió su resumen, registra los recuentos y relanza
`FallosAlEnviar`: la invocación falla y Lambda la reintenta (invocación asíncrona, 2 veces; los
185 intentos del Scheduler solo cubren la entrega). Las marcas impiden repetir los emails.

Los logs y la respuesta solo llevan recuentos y el mes: ni usuarios, ni cifras, ni el texto de
la IA. Métricas de negocio: resúmenes enviados y fallidos.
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

from contextos.resumen_ia.aplicacion.generar_resumenes_del_mes import (
    FallosAlEnviar,
    GenerarResumenesDelMes,
    ResultadoDelEnvio,
)
from contextos.resumen_ia.entrada.dependencias import generar_desde_entorno
from contextos.resumen_ia.entrada.peticion_del_generador import PeticionNoValida, leer_mes
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="generador-resumen-ia")
tracer = trazador("generador-resumen-ia")
metrics = Metrics(service="generador-resumen-ia")


@cache
def _caso_de_uso() -> GenerarResumenesDelMes:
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
    try:
        mes = leer_mes(event)
    except PeticionNoValida as error:
        logger.warning("Petición no válida", motivo=str(error))
        raise
    try:
        resultado = _caso_de_uso().ejecutar(mes)
    except FallosAlEnviar as error:
        _registrar(error.resultado)
        logger.error("Resúmenes sin enviar (reintento)", **_recuentos(error.resultado))
        raise
    _registrar(resultado)
    logger.info("Resúmenes del mes", **_recuentos(resultado))
    return _recuentos(resultado)


def _registrar(resultado: ResultadoDelEnvio) -> None:
    metrics.add_metric(name="ResumenesIAEnviados", unit=MetricUnit.Count, value=resultado.enviados)
    metrics.add_metric(name="ResumenesIAFallidos", unit=MetricUnit.Count, value=resultado.fallidos)


def _recuentos(resultado: ResultadoDelEnvio) -> dict[str, Any]:
    return {
        "mes": str(resultado.mes),
        "enviados": resultado.enviados,
        "yaEnviados": resultado.ya_enviados,
        "sinMovimientos": resultado.sin_movimientos,
        "sinComentario": resultado.sin_comentario,
        "fallidos": resultado.fallidos,
    }
