"""Handler de `finanzas-portabilidad-archivos` (disparador: notificación de S3, plan 3.5).

Solo traduce: la clave del objeto que llega al bucket → su caso de uso, uno por sufijo:
- `<sub>/exportaciones/<id>/<contexto>.parte.json` → montar el ZIP si están todas las partes;
- `<sub>/importaciones/<id>/archivo.subida.zip` (con su ETag) → validar la subida;
- `<sub>/importaciones/<id>/<contexto>.resultado.json` → recoger el resultado y, si ya están las
  cuatro partes, completar la importación.
Una clave con otra forma se ignora. Si algo falla, la excepción sale: S3 invoca de forma
asíncrona, Lambda reintenta y, al final, el evento va a `finanzas-portabilidad-fallidos`.
Repetirlo es seguro (los casos de uso son condicionales).

Logs: el id de la exportación o importación como `correlation_id`. Nunca el contenido ni el
`sub` (la clave de S3 lo lleva: no se registra).
"""

from __future__ import annotations

from functools import cache
from typing import Any
from urllib.parse import unquote_plus

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.utilities.typing import LambdaContext

from contextos.portabilidad.aplicacion.claves import ClaveLeida, TipoDeObjeto, leer_clave
from contextos.portabilidad.entrada.dependencias import (
    CasosDeArchivos,
    casos_de_archivos_desde_entorno,
)
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="portabilidad-archivos")
tracer = trazador("portabilidad-archivos")
metrics = Metrics(service="portabilidad-archivos")


@cache
def _casos() -> CasosDeArchivos:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return casos_de_archivos_desde_entorno()


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> None:
    for registro in event.get("Records", []):
        objeto = registro.get("s3", {}).get("object", {})
        # S3 entrega la clave codificada como en una URL (los espacios, como "+").
        clave = leer_clave(unquote_plus(str(objeto.get("key", ""))))
        if clave is None:
            logger.warning("Objeto con una clave inesperada: se ignora")
            continue
        logger.set_correlation_id(clave.id)
        _atender(clave, objeto.get("eTag"))
        logger.info("Objeto de portabilidad atendido", tipo=clave.tipo.value)


def _atender(clave: ClaveLeida, etag: object) -> None:
    casos = _casos()
    if clave.tipo is TipoDeObjeto.PARTE_EXPORTADA:
        casos.montar.ejecutar(clave.usuario_id, clave.id)
    elif clave.tipo is TipoDeObjeto.SUBIDA:
        # El ETag identifica esta versión de la subida: si se vuelve a subir, cambia (S-B1).
        if not isinstance(etag, str) or not etag:
            logger.warning("Subida sin ETag en el evento: se ignora")
            return
        casos.validar.ejecutar(clave.usuario_id, clave.id, etag)
    elif clave.contexto is not None:
        casos.recoger.ejecutar(clave.usuario_id, clave.id, clave.contexto)
        casos.completar.ejecutar(clave.usuario_id, clave.id)
