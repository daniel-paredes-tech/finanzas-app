"""Lambda `finanzas-portabilidad-api`: la API HTTP de portabilidad (mejora 05, ADR 0036).

Handler: `contextos.portabilidad.entrada.api.handler`.

Solo traduce (CLAUDE.md 3.1): lee la petición, llama al caso de uso y convierte el resultado o
el error en la respuesta del contrato. El ZIP no pasa por aquí: el navegador lo sube directo a
S3 con la presigned POST y lo descarga con una URL firmada.

Observabilidad y privacidad (CLAUDE.md 3.6, plan 9.3): logs JSON con `correlation_id`, sin el
evento ni la respuesta (llevan la firma y las claves de S3, que contienen el `sub`).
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
from aws_lambda_powertools.metrics import MetricUnit
from aws_lambda_powertools.utilities.idempotency import idempotent_function
from aws_lambda_powertools.utilities.idempotency.exceptions import (
    IdempotencyAlreadyInProgressError,
    IdempotencyValidationError,
)
from aws_lambda_powertools.utilities.typing import LambdaContext

from compartido.errores_en_logs import resumen_del_error
from compartido.identidad import NoAutenticado, usuario_de_claims
from compartido.peticion_http import (
    PeticionInvalida,
    cabeceras_en_minusculas,
    clave_de_idempotencia,
    cuerpo_json,
)
from compartido.problemas import CONTENT_TYPE, Problema, TipoDeProblema
from compartido.sin_cache import sin_cache
from contextos.portabilidad.dominio.errores import (
    CupoAgotado,
    ExportacionNoEncontrada,
    ExportacionYaExiste,
    ImportacionNoConfirmable,
    ImportacionNoEncontrada,
    ImportacionYaExiste,
)
from contextos.portabilidad.entrada import peticion
from contextos.portabilidad.entrada.dependencias import (
    PREFIJO_CONFIRMAR,
    PREFIJO_IDEMPOTENCIA,
    PREFIJO_URL_SUBIDA,
    Dependencias,
)
from contextos.portabilidad.entrada.respuestas import (
    exportacion_a_json,
    importacion_a_json,
    url_a_json,
)
from plataforma.cupo.entrada.cupo_http import instalar_cupo
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="portabilidad-api")
tracer = trazador("portabilidad-api")
metrics = Metrics(service="portabilidad-api")

RUTA_EXPORTACIONES = "/v1/portabilidad/exportaciones"
Idempotente = Callable[..., dict[str, Any]]


def crear_app(dependencias: Dependencias) -> APIGatewayHttpResolver:
    app = APIGatewayHttpResolver()
    # ADR 0019: antes de cada ruta, el cupo diario general de la persona (429 si se ha agotado).
    instalar_cupo(app, dependencias.cupo)
    exportar = _idempotente(dependencias, PREFIJO_IDEMPOTENCIA, _exportar)
    pedir_subida = _idempotente(dependencias, PREFIJO_URL_SUBIDA, _pedir_subida)
    confirmar = _idempotente(dependencias, PREFIJO_CONFIRMAR, _confirmar)

    def datos(clave: str, cuerpo: dict[str, Any]) -> dict[str, Any]:
        usuario = usuario_de_claims(app.current_event.request_context.authorizer.jwt_claim)
        dependencias.config_idempotencia.register_lambda_context(app.lambda_context)
        return {"usuario": usuario, "clave": clave, "cuerpo": cuerpo}

    @app.post("/v1/portabilidad/exportaciones")
    def pedir_exportacion() -> Response[Any]:
        clave = clave_de_idempotencia(cabeceras_en_minusculas(app.current_event.headers))
        cuerpo = cuerpo_json(app.current_event.decoded_body)
        respuesta = exportar(datos_peticion=datos(clave, cuerpo), dependencias=dependencias)
        return _json(202, respuesta, Location=f"{RUTA_EXPORTACIONES}/{respuesta['id']}")

    @app.get("/v1/portabilidad/exportaciones/<id_>")
    def obtener_exportacion(id_: str) -> Response[Any]:
        usuario = usuario_de_claims(app.current_event.request_context.authorizer.jwt_claim)
        caso = dependencias.obtener_exportacion
        exportacion, url = caso.ejecutar(usuario, peticion.id_de_ruta(id_))
        return _json(200, exportacion_a_json(exportacion, url))

    @app.post("/v1/portabilidad/importaciones/url-subida")
    def pedir_url_de_subida() -> Response[Any]:
        clave = clave_de_idempotencia(cabeceras_en_minusculas(app.current_event.headers))
        cuerpo = cuerpo_json(app.current_event.decoded_body)
        respuesta = pedir_subida(datos_peticion=datos(clave, cuerpo), dependencias=dependencias)
        return _json(201, respuesta)

    @app.get("/v1/portabilidad/importaciones/<id_>")
    def obtener_importacion(id_: str) -> Response[Any]:
        usuario = usuario_de_claims(app.current_event.request_context.authorizer.jwt_claim)
        importacion = dependencias.obtener_importacion.ejecutar(usuario, peticion.id_de_ruta(id_))
        return _json(200, importacion_a_json(importacion, dependencias.reloj()))

    @app.post("/v1/portabilidad/importaciones/<id_>/confirmar")
    def confirmar_importacion(id_: str) -> Response[Any]:
        clave = clave_de_idempotencia(cabeceras_en_minusculas(app.current_event.headers))
        cuerpo = {"id": peticion.id_de_ruta(id_)}
        return _json(202, confirmar(datos_peticion=datos(clave, cuerpo), dependencias=dependencias))

    _registrar_errores(app)
    return app


# --- Lo que se guarda 24 h por cada POST (si falla, no se guarda nada) ---------------------------


def _idempotente(
    dependencias: Dependencias, prefijo: str, funcion: Callable[..., dict[str, Any]]
) -> Idempotente:
    envuelta: Idempotente = idempotent_function(
        data_keyword_argument="datos_peticion",
        persistence_store=dependencias.persistencia_idempotencia,
        config=dependencias.config_idempotencia,
        key_prefix=prefijo,
    )(funcion)
    return envuelta


def _exportar(datos_peticion: dict[str, Any], dependencias: Dependencias) -> dict[str, Any]:
    id_ = peticion.id_de_cuerpo(datos_peticion["cuerpo"])
    exportacion = dependencias.exportar.ejecutar(datos_peticion["usuario"], id_)
    metrics.add_metric(name="ExportacionesPedidas", unit=MetricUnit.Count, value=1)
    return exportacion_a_json(exportacion, None)


def _pedir_subida(datos_peticion: dict[str, Any], dependencias: Dependencias) -> dict[str, Any]:
    id_ = peticion.id_de_cuerpo(datos_peticion["cuerpo"])
    _, url = dependencias.pedir_subida.ejecutar(datos_peticion["usuario"], id_)
    metrics.add_metric(name="ImportacionesEmpezadas", unit=MetricUnit.Count, value=1)
    return url_a_json(id_, url)


def _confirmar(datos_peticion: dict[str, Any], dependencias: Dependencias) -> dict[str, Any]:
    id_ = str(datos_peticion["cuerpo"]["id"])
    importacion = dependencias.confirmar.ejecutar(datos_peticion["usuario"], id_)
    metrics.add_metric(name="ImportacionesConfirmadas", unit=MetricUnit.Count, value=1)
    return importacion_a_json(importacion, dependencias.reloj())


# --- Errores → problem+json -----------------------------------------------------------------------

_PROBLEMA_DE_CADA_ERROR: dict[type[Exception], TipoDeProblema] = {
    ExportacionNoEncontrada: TipoDeProblema.NO_ENCONTRADA,
    ImportacionNoEncontrada: TipoDeProblema.NO_ENCONTRADA,
    NotFoundError: TipoDeProblema.NO_ENCONTRADA,
    ExportacionYaExiste: TipoDeProblema.CONFLICTO,
    ImportacionYaExiste: TipoDeProblema.CONFLICTO,
    ImportacionNoConfirmable: TipoDeProblema.CONFLICTO,
    IdempotencyAlreadyInProgressError: TipoDeProblema.PETICION_EN_CURSO,
    IdempotencyValidationError: TipoDeProblema.CLAVE_DE_IDEMPOTENCIA_REUTILIZADA,
}


def _registrar_errores(app: APIGatewayHttpResolver) -> None:
    # Registrados llamando a exception_handler(...)(función): ver plantillas/entrada/api.py.
    app.exception_handler(PeticionInvalida)(_peticion_invalida)
    app.exception_handler(NoAutenticado)(_no_autenticado)
    app.exception_handler(CupoAgotado)(_cupo_agotado)
    for tipo_error, tipo_problema in _PROBLEMA_DE_CADA_ERROR.items():
        app.exception_handler(tipo_error)(_responder_con(tipo_problema))
    app.exception_handler(Exception)(_error_interno)


def _peticion_invalida(error: PeticionInvalida) -> Response[Any]:
    return _problema(Problema(TipoDeProblema.VALIDACION, errores=error.errores))


def _no_autenticado(error: NoAutenticado) -> Response[Any]:
    logger.warning("Identidad rechazada", motivo=error.motivo)
    return _problema(Problema(TipoDeProblema.NO_AUTENTICADO))


def _cupo_agotado(error: CupoAgotado) -> Response[Any]:
    """D6: el cupo propio de exportaciones e importaciones (3 al día), como el de fotos."""
    metrics.add_metric(name="CupoDePortabilidadAgotado", unit=MetricUnit.Count, value=1)
    return _problema(
        Problema(TipoDeProblema.CUPO_AGOTADO, detalle=str(error)),
        {"Retry-After": str(error.reintentar_en_segundos)},
    )


def _error_interno(error: Exception) -> Response[Any]:
    logger.error("Error no previsto", extra=resumen_del_error(error))
    return _problema(Problema(TipoDeProblema.ERROR_INTERNO))


def _responder_con(tipo: TipoDeProblema) -> Callable[[Exception], Response[Any]]:
    def responder(_: Exception) -> Response[Any]:
        return _problema(Problema(tipo))

    return responder


def _json(status: int, cuerpo: Any, **cabeceras: str) -> Response[Any]:
    return Response(
        status_code=status,
        content_type="application/json",
        body=_a_texto(cuerpo),
        headers=cabeceras or None,
    )


def _problema(problema: Problema, cabeceras: dict[str, str] | None = None) -> Response[Any]:
    return Response(
        status_code=problema.tipo.status,
        content_type=CONTENT_TYPE,
        body=_a_texto(problema.cuerpo()),
        headers=cabeceras,
    )


def _a_texto(cuerpo: Any) -> str:
    return json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":"))


@cache
def _app() -> APIGatewayHttpResolver:
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    return crear_app(Dependencias.desde_entorno(logger.get_correlation_id))


@logger.inject_lambda_context(
    correlation_id_path=correlation_paths.API_GATEWAY_HTTP, log_event=False
)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return sin_cache(_app().resolve(event, context))
