"""Handler de `finanzas-publicador-eventos` (disparador: DynamoDB Streams, ADR 0015).

Solo traduce: registros del stream → `CambioDeItem` → caso de uso → respuesta de fallos
parciales (`ReportBatchItemFailures`). Con ella Lambda reintenta desde el primer registro que
falló, sin repetir los anteriores.

No se usa el `BatchProcessor` de Powertools: trata cada registro por separado, y aquí hace falta
agrupar las llamadas a `PutEvents` (de 10 en 10) y parar en el primer fallo para no desordenar
el shard.

Privacidad (docs/producto.md): nunca se registran las imágenes ni el `detail` de los eventos;
solo contadores, posiciones y tipos de error.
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

from plataforma.publicador.aplicacion.publicar_cambios import PublicarCambios
from plataforma.publicador.entrada.dependencias import publicar_cambios_desde_entorno
from plataforma.publicador.entrada.registros_stream import a_cambios_hasta_el_primer_ilegible
from plataforma.trazas.entrada.trazador import trazador

# service fijo en el código (como en plantillas, ADR 0012): los handlers comparten la sesión de
# pytest, y con el nombre por variable de entorno dos loggers serían el mismo.
logger = Logger(service="publicador")
tracer = trazador("publicador")
metrics = Metrics(service="publicador")


@cache
def _caso_de_uso() -> PublicarCambios:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return publicar_cambios_desde_entorno()


def procesar(event: dict[str, Any], caso_de_uso: PublicarCambios) -> dict[str, Any]:
    registros = event.get("Records", [])
    cambios, ilegible = a_cambios_hasta_el_primer_ilegible(registros)
    resultado = caso_de_uso.ejecutar(cambios)

    metrics.add_metric(name="EventosPublicados", unit=MetricUnit.Count, value=resultado.publicados)
    metrics.add_metric(name="RegistrosIgnorados", unit=MetricUnit.Count, value=resultado.ignorados)

    if resultado.fallo is not None:
        posicion: str | None = resultado.fallo.posicion
        motivo = resultado.fallo.motivo
    elif ilegible is not None:
        posicion, motivo = ilegible.posicion, type(ilegible).__name__
    else:
        logger.info(
            "Lote publicado",
            registros=len(registros),
            publicados=resultado.publicados,
            ignorados=resultado.ignorados,
        )
        return {"batchItemFailures": []}

    metrics.add_metric(name="LotesConFallos", unit=MetricUnit.Count, value=1)
    logger.warning(
        "Lote publicado en parte",
        registros=len(registros),
        posicion=posicion,
        motivo=motivo,
        publicados=resultado.publicados,
        ignorados=resultado.ignorados,
    )
    if posicion is None:
        # Sin número de secuencia no se puede señalar el registro: se falla el lote entero, y
        # Lambda lo reintenta y lo parte en dos (bisect) hasta aislarlo.
        raise RuntimeError("Registro del stream sin número de secuencia.")
    return {"batchItemFailures": [{"itemIdentifier": posicion}]}


@logger.inject_lambda_context(log_event=False)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return procesar(event, _caso_de_uso())
