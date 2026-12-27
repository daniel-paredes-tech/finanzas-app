"""Handler de `finanzas-solicitudes-transacciones` (disparador: cola SQS, ADR 0005 y 0020).

Solo traduce: cada mensaje (el evento `TransaccionSolicitada` entero) → caso de uso. Devuelve
los mensajes que fallan en `batchItemFailures` (ReportBatchItemFailures): SQS reintenta solo
esos y, tras varios intentos, los manda a la cola de fallidos. Repetir es seguro.

**Dosificación (ADR 0020, E4):** deja `PAUSA_ENTRE_CREACIONES` entre un mensaje y el siguiente.
Con la concurrencia máxima del mapeo (2), son unas 4 transacciones por segundo: cada una hace
que los proyectores relean su mes, y así no se superan los techos de la tabla.

Logs: el `correlation_id` de cada solicitud (el de la importación). Nunca el concepto ni el
importe.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from functools import cache
from typing import Any

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.errores_en_logs import resumen_del_error
from contextos.transacciones.aplicacion.crear_transaccion_solicitada import (
    CrearTransaccionSolicitada,
    OrigenNoSolicitable,
)
from contextos.transacciones.entrada.dependencias import crear_solicitadas_desde_entorno
from contextos.transacciones.entrada.evento_solicitud import SolicitudNoValida, leer_solicitud
from plataforma.trazas.entrada.trazador import trazador

PAUSA_ENTRE_CREACIONES = 0.5  # segundos

# service fijo y distinto por Lambda: comparten paquete y sesión de pytest (ADR 0012).
logger = Logger(service="solicitudes-transacciones")
tracer = trazador("solicitudes-transacciones")
metrics = Metrics(service="solicitudes-transacciones")

# Se sustituye en los tests para no esperar de verdad.
dormir: Callable[[float], None] = time.sleep


@cache
def _caso_de_uso() -> CrearTransaccionSolicitada:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return crear_solicitadas_desde_entorno(correlacion=logger.get_correlation_id)


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    fallidos: list[dict[str, str]] = []
    for posicion, registro in enumerate(event.get("Records", [])):
        if posicion > 0:
            dormir(PAUSA_ENTRE_CREACIONES)
        id_mensaje = str(registro.get("messageId"))
        if not _procesar(registro, id_mensaje):
            fallidos.append({"itemIdentifier": id_mensaje})
    return {"batchItemFailures": fallidos}


def _procesar(registro: dict[str, Any], id_mensaje: str) -> bool:
    """True si el mensaje queda resuelto (creado, repetido o borrado a propósito)."""
    try:
        solicitud = leer_solicitud(json.loads(registro.get("body") or ""))
    except (json.JSONDecodeError, SolicitudNoValida) as error:
        motivo = str(error) if isinstance(error, SolicitudNoValida) else "No es JSON."
        logger.warning("Solicitud no válida", motivo=motivo, idMensaje=id_mensaje)
        return False
    logger.set_correlation_id(solicitud.correlation_id)
    try:
        resultado = _caso_de_uso().ejecutar(
            solicitud.usuario_id,
            solicitud.id,
            solicitud.datos,
            solicitud.origen,
            solicitud.origen_id,
            desde_portabilidad=solicitud.desde_portabilidad,
        )
    except OrigenNoSolicitable as error:
        logger.warning("Solicitud no válida", motivo=str(error), idMensaje=id_mensaje)
        return False
    except Exception as error:
        logger.error(
            "Error al crear la transacción pedida",
            extra={"idMensaje": id_mensaje, **resumen_del_error(error)},
        )
        return False
    metrics.add_metric(name=f"Solicitudes_{resultado.name}", unit=MetricUnit.Count, value=1)
    logger.info("Solicitud resuelta", resultado=resultado.value, idMensaje=id_mensaje)
    return True
