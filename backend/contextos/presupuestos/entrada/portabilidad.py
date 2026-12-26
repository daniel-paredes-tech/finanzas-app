"""Handler de `finanzas-presupuestos-portabilidad` (disparador: EventBridge, mejora 05, ADR 0036).

Solo traduce: `ExportacionSolicitada` → escribir la parte de presupuestos; `ImportacionConfirmada`
→ cargar la parte importada (con las marcas de aviso, D4). Los dos eventos solo llevan
identificadores. Un evento que no cumple el contrato se descarta con un aviso. Si algo falla, la
excepción sale: Lambda reintenta y, al final, el evento va a su cola de fallidos.

Logs: el id de la exportación o importación como `correlation_id`; nunca el `sub` ni datos.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import cache
from typing import Any

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.ids import es_sub, es_uuid_v4
from contextos.presupuestos.entrada.dependencias import (
    CasosDePortabilidad,
    portabilidad_desde_entorno,
)
from plataforma.trazas.entrada.trazador import trazador

CONTEXTO = "presupuestos"
FUENTE = "finanzas.portabilidad"
CLAVE_DE_CADA_EVENTO = {
    "ExportacionSolicitada": "exportacion",
    "ImportacionConfirmada": "importacion",
}

logger = Logger(service="presupuestos-portabilidad")
tracer = trazador("presupuestos-portabilidad")
metrics = Metrics(service="presupuestos-portabilidad")


def _avisar_acceso_denegado(codigo: str) -> None:
    """Solo el código de S3: la clave lleva el `sub` (plan 18.3)."""
    logger.warning(
        "Parte no accesible (403): se trata como no encontrada", extra={"codigo_error": codigo}
    )


@cache
def _casos() -> CasosDePortabilidad:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return portabilidad_desde_entorno(_avisar_acceso_denegado)


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    leido = leer_evento(event)
    if leido is None:
        logger.warning("Evento de portabilidad no válido o de otra parte: se descarta")
        return
    nombre, usuario, id_ = leido
    logger.set_correlation_id(id_)
    if nombre == "ExportacionSolicitada":
        _casos().exportar.ejecutar(usuario, id_)
    else:
        _casos().importar.ejecutar(usuario, id_)
    logger.info("Evento de portabilidad atendido", evento=nombre)


def leer_evento(evento: Mapping[str, Any]) -> tuple[str, str, str] | None:
    """(nombre del evento, usuario, id), o None si no cumple el contrato o no pide esta parte."""
    nombre = evento.get("detail-type")
    detalle = evento.get("detail")
    if evento.get("source") != FUENTE or nombre not in CLAVE_DE_CADA_EVENTO:
        return None
    if not isinstance(detalle, Mapping) or type(detalle.get("version")) is not int:
        return None
    cuerpo = detalle.get(CLAVE_DE_CADA_EVENTO[str(nombre)])
    usuario = detalle.get("usuarioId")
    if not isinstance(cuerpo, Mapping) or not es_sub(usuario) or detalle["version"] != 1:
        return None
    id_ = cuerpo.get("id")
    partes = cuerpo.get("partes")
    if not isinstance(id_, str) or not es_uuid_v4(id_) or not isinstance(partes, list):
        return None
    return (str(nombre), usuario, id_) if CONTEXTO in partes else None
