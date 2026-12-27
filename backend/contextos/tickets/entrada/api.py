"""Lambda `finanzas-tickets-api`: la API HTTP de tickets (ADR 0024).

Handler: `contextos.tickets.entrada.api.handler`.

Solo traduce (CLAUDE.md 3.1): lee la petición, llama al caso de uso y convierte el resultado o
el error en la respuesta del contrato. La foto no pasa por aquí: el navegador la sube directa a
S3 con la presigned POST que devuelve `POST /v1/tickets/url-subida`. Confirmar un ticket
tampoco: el cliente registra la transacción con `POST /v1/transacciones` (ADR 0005).

Observabilidad y privacidad (CLAUDE.md 3.6): logs JSON con `correlation_id`, sin el evento, sin
la respuesta (lleva la firma de la subida o los datos del ticket).
"""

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
from compartido.etag import FaltaIfMatch, etag
from compartido.identidad import NoAutenticado, usuario_de_claims
from compartido.peticion_http import (
    PeticionInvalida,
    cabeceras_en_minusculas,
    clave_de_idempotencia,
    cuerpo_json,
    version_esperada,
)
from compartido.problemas import CONTENT_TYPE, Problema, TipoDeProblema
from compartido.sin_cache import sin_cache
from contextos.tickets.dominio.errores import (
    CupoDeFotosAgotado,
    TicketNoEncontrado,
    TicketYaExiste,
    VersionDistinta,
)
from contextos.tickets.entrada import peticion
from contextos.tickets.entrada.dependencias import PREFIJO_IDEMPOTENCIA, Dependencias
from contextos.tickets.entrada.respuestas import lista_a_json, ticket_a_json, url_a_json
from plataforma.cupo.entrada.cupo_http import instalar_cupo
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="tickets-api")
tracer = trazador("tickets-api")
metrics = Metrics(service="tickets-api")


def crear_app(dependencias: Dependencias) -> APIGatewayHttpResolver:
    app = APIGatewayHttpResolver()
    # ADR 0019: antes de cada ruta, el cupo diario general de la persona (429 si se ha agotado).
    instalar_cupo(app, dependencias.cupo)

    def usuario_del_token() -> str:
        return usuario_de_claims(app.current_event.request_context.authorizer.jwt_claim)

    def pedir_sin_repeticiones(datos_peticion: dict[str, Any]) -> dict[str, Any]:
        """Lo que se guarda 24 h: la respuesta con la URL. Si falla (cupo, id repetido), no se
        guarda nada y se puede reintentar con la misma clave."""
        id_ticket = peticion.id_de_cuerpo(datos_peticion["cuerpo"])
        _, url = dependencias.pedir.ejecutar(datos_peticion["usuario"], id_ticket)
        metrics.add_metric(name="FotosPedidas", unit=MetricUnit.Count, value=1)
        return url_a_json(id_ticket, url)

    pedir: Callable[..., dict[str, Any]] = idempotent_function(
        data_keyword_argument="datos_peticion",
        persistence_store=dependencias.persistencia_idempotencia,
        config=dependencias.config_idempotencia,
        key_prefix=PREFIJO_IDEMPOTENCIA,
    )(pedir_sin_repeticiones)

    @app.post("/v1/tickets/url-subida")
    def pedir_url_de_subida() -> Response[Any]:
        usuario = usuario_del_token()
        clave = clave_de_idempotencia(cabeceras_en_minusculas(app.current_event.headers))
        cuerpo = cuerpo_json(app.current_event.decoded_body)
        dependencias.config_idempotencia.register_lambda_context(app.lambda_context)
        return _json(
            201, pedir(datos_peticion={"usuario": usuario, "clave": clave, "cuerpo": cuerpo})
        )

    @app.get("/v1/tickets")
    def listar_tickets() -> Response[Any]:
        tickets, truncado = dependencias.listar.ejecutar(usuario_del_token())
        return _json(200, lista_a_json(tickets, truncado, dependencias.reloj()))

    @app.get("/v1/tickets/<id_>")
    def obtener_ticket(id_: str) -> Response[Any]:
        usuario = usuario_del_token()
        ticket = dependencias.obtener.ejecutar(usuario, peticion.id_de_ruta(id_))
        return _json(200, ticket_a_json(ticket, dependencias.reloj()), ETag=etag(ticket.version))

    @app.delete("/v1/tickets/<id_>")
    def eliminar_ticket(id_: str) -> Response[Any]:
        cabeceras = cabeceras_en_minusculas(app.current_event.headers)
        usuario = usuario_del_token()
        id_ruta = peticion.id_de_ruta(id_)
        dependencias.eliminar.ejecutar(usuario, id_ruta, version_esperada(cabeceras))
        return Response(status_code=204)

    # --- Errores → problem+json ------------------------------------------------------------
    # Registrados llamando a exception_handler(...)(función): ver plantillas/entrada/api.py.

    def peticion_invalida(error: PeticionInvalida) -> Response[Any]:
        return _problema(Problema(TipoDeProblema.VALIDACION, errores=error.errores))

    def no_autenticado(error: NoAutenticado) -> Response[Any]:
        logger.warning("Identidad rechazada", motivo=error.motivo)
        return _problema(Problema(TipoDeProblema.NO_AUTENTICADO))

    def cupo_de_fotos_agotado(error: CupoDeFotosAgotado) -> Response[Any]:
        metrics.add_metric(name="CupoDeFotosAgotado", unit=MetricUnit.Count, value=1)
        return _problema(
            Problema(TipoDeProblema.CUPO_AGOTADO, detalle=str(error)),
            {"Retry-After": str(error.reintentar_en_segundos)},
        )

    def error_interno(error: Exception) -> Response[Any]:
        logger.error("Error no previsto", extra=resumen_del_error(error))
        return _problema(Problema(TipoDeProblema.ERROR_INTERNO))

    app.exception_handler(PeticionInvalida)(peticion_invalida)
    app.exception_handler(NoAutenticado)(no_autenticado)
    app.exception_handler(CupoDeFotosAgotado)(cupo_de_fotos_agotado)
    for tipo_error, tipo_problema in _PROBLEMA_DE_CADA_ERROR.items():
        app.exception_handler(tipo_error)(_responder_con(tipo_problema))
    app.exception_handler(Exception)(error_interno)
    return app


_PROBLEMA_DE_CADA_ERROR: dict[type[Exception], TipoDeProblema] = {
    TicketNoEncontrado: TipoDeProblema.NO_ENCONTRADA,
    NotFoundError: TipoDeProblema.NO_ENCONTRADA,
    TicketYaExiste: TipoDeProblema.CONFLICTO,
    VersionDistinta: TipoDeProblema.VERSION_DISTINTA,
    FaltaIfMatch: TipoDeProblema.FALTA_IF_MATCH,
    IdempotencyAlreadyInProgressError: TipoDeProblema.PETICION_EN_CURSO,
    IdempotencyValidationError: TipoDeProblema.CLAVE_DE_IDEMPOTENCIA_REUTILIZADA,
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
    return crear_app(Dependencias.desde_entorno())


@logger.inject_lambda_context(
    correlation_id_path=correlation_paths.API_GATEWAY_HTTP, log_event=False
)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return sin_cache(_app().resolve(event, context))
