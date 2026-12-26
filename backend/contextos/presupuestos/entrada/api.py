"""Lambda `finanzas-presupuestos-api`: la API HTTP de presupuestos (ADR 0022).

Handler: `contextos.presupuestos.entrada.api.handler`.

Solo traduce (CLAUDE.md 3.1): lee la petición, llama al caso de uso y convierte el resultado o
el error en la respuesta del contrato. Sin `POST` y, por tanto, sin `Idempotency-Key`: el `PUT`
que crea va con `If-None-Match: *` y el que cambia, con `If-Match`.

Observabilidad y privacidad, como plantillas: logs JSON con `correlation_id`, sin el evento ni
la respuesta (importes y el token). Métrica `PresupuestosCreados`.
"""

import json
from collections.abc import Callable
from functools import cache
from typing import Any

import boto3
import botocore
from aws_lambda_powertools import Logger, Metrics
from aws_lambda_powertools.event_handler import APIGatewayHttpResolver, Response
from aws_lambda_powertools.event_handler.exceptions import NotFoundError
from aws_lambda_powertools.logging import correlation_paths
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.shared.version import VERSION as powertools_version
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.errores_en_logs import resumen_del_error
from compartido.etag import FaltaIfMatch, etag
from compartido.identidad import NoAutenticado, usuario_de_claims
from compartido.peticion_http import (
    PeticionInvalida,
    cabeceras_en_minusculas,
    cuerpo_json,
    version_esperada,
)
from compartido.problemas import CONTENT_TYPE, Problema, TipoDeProblema
from compartido.sin_cache import sin_cache
from contextos.presupuestos.dominio.errores import (
    PresupuestoInvalido,
    PresupuestoNoEncontrado,
    PresupuestoYaExiste,
    VersionDistinta,
)
from contextos.presupuestos.entrada import peticion
from contextos.presupuestos.entrada.dependencias import Dependencias
from contextos.presupuestos.entrada.respuestas import (
    presupuesto_a_json,
    problema_de_validacion,
    ruta_de,
)
from plataforma.cupo.entrada.cupo_http import instalar_cupo
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="presupuestos")
tracer = trazador("presupuestos")
metrics = Metrics(service="presupuestos")


def crear_app(dependencias: Dependencias) -> APIGatewayHttpResolver:
    """Las rutas y los manejadores de errores, con las dependencias inyectadas."""
    app = APIGatewayHttpResolver()
    instalar_cupo(app, dependencias.cupo)  # ADR 0019

    def cabeceras() -> dict[str, str]:
        return cabeceras_en_minusculas(app.current_event.headers)

    def usuario_del_token() -> str:
        """El sub del access token que ha validado el authorizer JWT (ADR 0011)."""
        return usuario_de_claims(app.current_event.request_context.authorizer.jwt_claim)

    @app.get("/v1/presupuestos")
    def listar_presupuestos() -> Response[Any]:
        listado = dependencias.listar.ejecutar(usuario_del_token())
        return _json(200, {"presupuestos": [presupuesto_a_json(p) for p in listado]})

    @app.get("/v1/presupuestos/<categoria>")
    def obtener_presupuesto(categoria: str) -> Response[Any]:
        usuario = usuario_del_token()
        presupuesto = dependencias.obtener.ejecutar(usuario, peticion.categoria_de_ruta(categoria))
        return _json(200, presupuesto_a_json(presupuesto), ETag=etag(presupuesto.version))

    @app.put("/v1/presupuestos/<categoria>")
    def definir_presupuesto(categoria: str) -> Response[Any]:
        cabeceras_peticion = cabeceras()
        usuario = usuario_del_token()
        categoria_ruta = peticion.categoria_de_ruta(categoria)
        version = peticion.version_del_put(cabeceras_peticion)
        limite = peticion.limite_de_cuerpo(cuerpo_json(app.current_event.decoded_body))
        if version is None:
            creado = dependencias.crear.ejecutar(usuario, categoria_ruta, limite)
            metrics.add_metric(name="PresupuestosCreados", unit=MetricUnit.Count, value=1)
            return _json(
                201, presupuesto_a_json(creado), ETag=etag(creado.version), Location=ruta_de(creado)
            )
        cambiado = dependencias.cambiar.ejecutar(usuario, categoria_ruta, version, limite)
        return _json(200, presupuesto_a_json(cambiado), ETag=etag(cambiado.version))

    @app.delete("/v1/presupuestos/<categoria>")
    def eliminar_presupuesto(categoria: str) -> Response[Any]:
        cabeceras_peticion = cabeceras()
        usuario = usuario_del_token()
        categoria_ruta = peticion.categoria_de_ruta(categoria)
        version = version_esperada(cabeceras_peticion)
        dependencias.eliminar.ejecutar(usuario, categoria_ruta, version)
        return Response(status_code=204)

    # --- Errores → problem+json (exception_handler(...)(f) y no @, por mypy --strict) -----

    def peticion_invalida(error: PeticionInvalida) -> Response[Any]:
        return _problema(Problema(TipoDeProblema.VALIDACION, errores=error.errores))

    def presupuesto_invalido(error: PresupuestoInvalido) -> Response[Any]:
        return _problema(problema_de_validacion(error))

    def no_autenticado(error: NoAutenticado) -> Response[Any]:
        logger.warning("Identidad rechazada", motivo=error.motivo)
        return _problema(Problema(TipoDeProblema.NO_AUTENTICADO))

    def error_interno(error: Exception) -> Response[Any]:
        logger.error("Error no previsto", extra=resumen_del_error(error))
        return _problema(Problema(TipoDeProblema.ERROR_INTERNO))

    app.exception_handler(PeticionInvalida)(peticion_invalida)
    app.exception_handler(PresupuestoInvalido)(presupuesto_invalido)
    app.exception_handler(NoAutenticado)(no_autenticado)
    for tipo_error, tipo_problema in _PROBLEMA_DE_CADA_ERROR.items():
        app.exception_handler(tipo_error)(_responder_con(tipo_problema))
    app.exception_handler(Exception)(error_interno)

    return app


_PROBLEMA_DE_CADA_ERROR: dict[type[Exception], TipoDeProblema] = {
    FaltaIfMatch: TipoDeProblema.FALTA_IF_MATCH,
    PresupuestoNoEncontrado: TipoDeProblema.NO_ENCONTRADA,
    NotFoundError: TipoDeProblema.NO_ENCONTRADA,  # ruta que no existe
    # If-None-Match: * sobre uno que existe: la precondición falla (RFC 9110), 412.
    PresupuestoYaExiste: TipoDeProblema.VERSION_DISTINTA,
    VersionDistinta: TipoDeProblema.VERSION_DISTINTA,
}


def _responder_con(tipo: TipoDeProblema) -> Callable[[Exception], Response[Any]]:
    def responder(_: Exception) -> Response[Any]:
        return _problema(Problema(tipo))

    return responder


def _json(status: int, cuerpo: Any, **cabeceras: str) -> Response[Any]:
    return Response(
        status_code=status,
        content_type="application/json",
        body=_a_texto(cuerpo),
        headers=cabeceras,
    )


def _problema(problema: Problema) -> Response[Any]:
    return Response(
        status_code=problema.tipo.status,
        content_type=CONTENT_TYPE,
        body=_a_texto(problema.cuerpo()),
    )


def _a_texto(cuerpo: Any) -> str:
    return json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":"))


@cache
def _app() -> APIGatewayHttpResolver:
    """Una sola vez por entorno de ejecución (arranque en frío)."""
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return crear_app(Dependencias.desde_entorno())


@logger.inject_lambda_context(
    correlation_id_path=correlation_paths.API_GATEWAY_HTTP, log_event=False
)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return sin_cache(_app().resolve(event, context))
