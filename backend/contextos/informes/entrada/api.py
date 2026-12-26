"""Lambda `finanzas-informes-api`: la API HTTP de informes, solo de lectura (ADR 0017).

Handler: `contextos.informes.entrada.api.handler`.

Solo traduce: lee los parámetros (`peticion.py`), llama al caso de uso y convierte el
resultado en el JSON del contrato (`respuestas.py`). Nunca se registran importes ni el evento.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from functools import cache
from typing import Any

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools import __version__ as powertools_version
from aws_lambda_powertools.event_handler import APIGatewayHttpResolver, Response
from aws_lambda_powertools.event_handler.exceptions import NotFoundError
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.errores_en_logs import resumen_del_error
from compartido.identidad import NoAutenticado, usuario_de_claims
from compartido.peticion_http import PeticionInvalida
from compartido.problemas import CONTENT_TYPE, Problema, TipoDeProblema
from compartido.sin_cache import sin_cache
from contextos.informes.entrada import peticion
from contextos.informes.entrada.dependencias import (
    Consultas,
    cliente_dynamodb,
    consultas,
    variable,
)
from contextos.informes.entrada.respuestas import (
    comparativa_a_json,
    evolucion_a_json,
    proyeccion_a_json,
    resumen_a_json,
)
from plataforma.cupo.entrada.cupo_http import Cupo, cupo_dynamodb, instalar_cupo
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="informes-api")
tracer = trazador("informes-api")
metrics = Metrics(service="informes-api")


def crear_app(consultas_: Consultas, cupo: Cupo) -> APIGatewayHttpResolver:
    app = APIGatewayHttpResolver()
    # ADR 0019: antes de cada ruta, el cupo diario de la persona (429 si se ha agotado).
    instalar_cupo(app, cupo)

    def usuario_del_token() -> str:
        """El sub del access token que ha validado el authorizer JWT (ADR 0011)."""
        return usuario_de_claims(app.current_event.request_context.authorizer.jwt_claim)

    def query(nombre: str) -> str | None:
        return app.current_event.get_query_string_value(nombre)

    @app.get("/v1/informes/resumen")
    def obtener_resumen() -> Response[Any]:
        usuario = usuario_del_token()
        mes = peticion.mes_de_query("mes", query("mes"))
        return _json(200, resumen_a_json(consultas_.resumen.ejecutar(usuario, mes)))

    @app.get("/v1/informes/evolucion")
    def obtener_evolucion() -> Response[Any]:
        usuario = usuario_del_token()
        hasta = peticion.mes_de_query("hasta", query("hasta"))
        meses = peticion.meses_de_query(query("meses"))
        peticion.comprobar_rango(hasta, meses)
        return _json(200, evolucion_a_json(consultas_.evolucion.ejecutar(usuario, hasta, meses)))

    @app.get("/v1/informes/proyeccion")
    def obtener_proyeccion() -> Response[Any]:
        usuario = usuario_del_token()
        hoy = peticion.hoy_de_query(query("hoy"), consultas_.reloj())
        return _json(200, proyeccion_a_json(consultas_.proyeccion.ejecutar(usuario, hoy)))

    @app.get("/v1/informes/comparativa")
    def obtener_comparativa() -> Response[Any]:
        usuario = usuario_del_token()
        mes = peticion.mes_de_query("mes", query("mes"))
        return _json(200, comparativa_a_json(consultas_.comparativa.ejecutar(usuario, mes)))

    # Registrados llamando a exception_handler(...)(función): ver plantillas/entrada/api.py.
    def peticion_invalida(error: PeticionInvalida) -> Response[Any]:
        return _problema(Problema(TipoDeProblema.VALIDACION, errores=error.errores))

    def no_autenticado(error: NoAutenticado) -> Response[Any]:
        logger.warning("Identidad rechazada", motivo=error.motivo)
        return _problema(Problema(TipoDeProblema.NO_AUTENTICADO))

    def no_encontrada(_: NotFoundError) -> Response[Any]:
        return _problema(Problema(TipoDeProblema.NO_ENCONTRADA))

    def error_interno(error: Exception) -> Response[Any]:
        logger.error("Error no previsto", extra=resumen_del_error(error))
        return _problema(Problema(TipoDeProblema.ERROR_INTERNO))

    manejadores: list[tuple[type[Exception], Callable[[Any], Response[Any]]]] = [
        (PeticionInvalida, peticion_invalida),
        (NoAutenticado, no_autenticado),
        (NotFoundError, no_encontrada),
        (Exception, error_interno),
    ]
    for tipo, manejador in manejadores:
        app.exception_handler(tipo)(manejador)
    return app


def _json(status: int, cuerpo: Any) -> Response[Any]:
    return Response(status_code=status, content_type="application/json", body=_a_texto(cuerpo))


def _problema(problema: Problema) -> Response[Any]:
    return Response(
        status_code=problema.tipo.status,
        content_type=CONTENT_TYPE,
        body=_a_texto(problema.cuerpo()),
    )


def _a_texto(cuerpo: Any) -> str:
    # Powertools solo convierte el cuerpo a JSON con application/json, no con problem+json.
    return json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":"))


@cache
def _app() -> APIGatewayHttpResolver:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    cliente = cliente_dynamodb()
    return crear_app(
        consultas(cliente, variable("TABLA_DATOS")),
        cupo_dynamodb(cliente, variable("TABLA_IDEMPOTENCIA")),
    )


@logger.inject_lambda_context(
    correlation_id_path=correlation_paths.API_GATEWAY_HTTP, log_event=False
)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return sin_cache(_app().resolve(event, context))
