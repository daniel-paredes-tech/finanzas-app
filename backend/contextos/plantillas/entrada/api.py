"""Lambda `finanzas-plantillas-api`: la API HTTP de plantillas.

Handler: `contextos.plantillas.entrada.api.handler`.

Solo traduce (CLAUDE.md 3.1): lee la petición (`peticion.py` y `compartido/peticion_http.py`),
llama al caso de uso y convierte el resultado o el error en la respuesta del contrato
(`respuestas.py`). Registrar un movimiento desde una plantilla no pasa por aquí: lo compone el
cliente con la API de transacciones (ADR 0005).

Observabilidad (CLAUDE.md 3.6) y privacidad (docs/producto.md), igual que transacciones:
- Logger: JSON con `correlation_id`. Nunca el evento (nombres, importes y el token en
  `Authorization`) ni la respuesta. Un rechazo de identidad deja un aviso con el motivo.
- Tracer: X-Ray, **sin** guardar la respuesta en la traza (`capture_response=False`).
- Metrics: `PlantillasCreadas`, solo cuando se crea de verdad (no en repeticiones).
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
    comprobar_campos,
    cuerpo_json,
    version_esperada,
)
from compartido.problemas import CONTENT_TYPE, Problema, TipoDeProblema
from compartido.sin_cache import sin_cache
from contextos.plantillas.dominio.errores import (
    LimiteDePlantillasAlcanzado,
    PlantillaInvalida,
    PlantillaNoEncontrada,
    PlantillaYaExiste,
    VersionDistinta,
)
from contextos.plantillas.entrada import peticion
from contextos.plantillas.entrada.dependencias import PREFIJO_IDEMPOTENCIA, Dependencias
from contextos.plantillas.entrada.respuestas import (
    plantilla_a_json,
    problema_de_validacion,
    ruta_de,
)
from plataforma.cupo.entrada.cupo_http import instalar_cupo
from plataforma.trazas.entrada.trazador import trazador

logger = Logger(service="plantillas")
tracer = trazador("plantillas")
metrics = Metrics(service="plantillas")


def crear_app(dependencias: Dependencias) -> APIGatewayHttpResolver:
    """Las rutas y los manejadores de errores, con las dependencias inyectadas."""
    app = APIGatewayHttpResolver()
    # ADR 0019: antes de cada ruta, el cupo diario de la persona (429 si se ha agotado).
    instalar_cupo(app, dependencias.cupo)

    def cabeceras() -> dict[str, str]:
        return cabeceras_en_minusculas(app.current_event.headers)

    def usuario_del_token() -> str:
        """El sub del access token que ha validado el authorizer JWT (ADR 0011)."""
        return usuario_de_claims(app.current_event.request_context.authorizer.jwt_claim)

    # --- Idempotencia del POST (CLAUDE.md 3.5) -------------------------------------------

    def crear_sin_repeticiones(datos_peticion: dict[str, Any]) -> dict[str, Any]:
        """Lo que se guarda (24 h) es su resultado: el JSON de la plantilla.

        Si lanza una excepción (también la del límite), Powertools no guarda nada: se puede
        corregir y reintentar con la misma clave.
        """
        cuerpo = datos_peticion["cuerpo"]
        comprobar_campos(cuerpo, peticion.CAMPOS_OBLIGATORIOS | {"id"}, peticion.CAMPOS_OPCIONALES)
        plantilla = dependencias.crear.ejecutar(
            datos_peticion["usuario"], cuerpo["id"], peticion.datos_de_cuerpo(cuerpo)
        )
        metrics.add_metric(name="PlantillasCreadas", unit=MetricUnit.Count, value=1)
        return plantilla_a_json(plantilla)

    # Sin @ por el mismo motivo que los manejadores de errores (ver más abajo).
    crear: Callable[..., dict[str, Any]] = idempotent_function(
        data_keyword_argument="datos_peticion",
        persistence_store=dependencias.persistencia_idempotencia,
        config=dependencias.config_idempotencia,
        key_prefix=PREFIJO_IDEMPOTENCIA,
    )(crear_sin_repeticiones)

    # --- Rutas ---------------------------------------------------------------------------

    @app.get("/v1/plantillas")
    def listar_plantillas() -> Response[Any]:
        listado = dependencias.listar.ejecutar(usuario_del_token())
        # `usos` solo en el listado (ADR 0018): GET, POST y PUT no dependen del contador.
        return _json(
            200, {"plantillas": [plantilla_a_json(f.plantilla) | {"usos": f.usos} for f in listado]}
        )

    @app.post("/v1/plantillas")
    def crear_plantilla() -> Response[Any]:
        cabeceras_peticion = cabeceras()
        usuario = usuario_del_token()
        clave = clave_de_idempotencia(cabeceras_peticion)
        cuerpo = cuerpo_json(app.current_event.decoded_body)
        # Powertools usa el tiempo que le queda a la Lambda para caducar los "en curso".
        dependencias.config_idempotencia.register_lambda_context(app.lambda_context)
        creada = crear(datos_peticion={"usuario": usuario, "clave": clave, "cuerpo": cuerpo})
        return _json(201, creada, ETag=etag(creada["version"]), Location=ruta_de(creada["id"]))

    @app.get("/v1/plantillas/<id_>")
    def obtener_plantilla(id_: str) -> Response[Any]:
        usuario = usuario_del_token()
        plantilla = dependencias.obtener.ejecutar(usuario, peticion.id_de_ruta(id_))
        return _json(200, plantilla_a_json(plantilla), ETag=etag(plantilla.version))

    @app.put("/v1/plantillas/<id_>")
    def editar_plantilla(id_: str) -> Response[Any]:
        cabeceras_peticion = cabeceras()
        usuario = usuario_del_token()
        id_ruta = peticion.id_de_ruta(id_)
        version = version_esperada(cabeceras_peticion)
        cuerpo = cuerpo_json(app.current_event.decoded_body)
        comprobar_campos(cuerpo, peticion.CAMPOS_OBLIGATORIOS, peticion.CAMPOS_OPCIONALES)
        editada = dependencias.editar.ejecutar(
            usuario, id_ruta, version, peticion.datos_de_cuerpo(cuerpo)
        )
        return _json(200, plantilla_a_json(editada), ETag=etag(editada.version))

    @app.delete("/v1/plantillas/<id_>")
    def eliminar_plantilla(id_: str) -> Response[Any]:
        cabeceras_peticion = cabeceras()
        usuario = usuario_del_token()
        id_ruta = peticion.id_de_ruta(id_)
        version = version_esperada(cabeceras_peticion)
        dependencias.eliminar.ejecutar(usuario, id_ruta, version)
        return Response(status_code=204)

    # --- Errores → problem+json ------------------------------------------------------------
    # Se registran llamando a exception_handler(...)(función) y no con @: el decorador de
    # Powertools no declara tipos y mypy --strict no deja que borre los de la función.

    def peticion_invalida(error: PeticionInvalida) -> Response[Any]:
        return _problema(Problema(TipoDeProblema.VALIDACION, errores=error.errores))

    def plantilla_invalida(error: PlantillaInvalida) -> Response[Any]:
        return _problema(problema_de_validacion(error))

    def no_autenticado(error: NoAutenticado) -> Response[Any]:
        # Solo el motivo, nunca el claim.
        logger.warning("Identidad rechazada", motivo=error.motivo)
        return _problema(Problema(TipoDeProblema.NO_AUTENTICADO))

    def error_interno(error: Exception) -> Response[Any]:
        # Al log, el tipo y el código (con el correlation_id), nunca la traza (H-09); al
        # cliente, solo un 500 genérico.
        logger.error("Error no previsto", extra=resumen_del_error(error))
        return _problema(Problema(TipoDeProblema.ERROR_INTERNO))

    app.exception_handler(PeticionInvalida)(peticion_invalida)
    app.exception_handler(PlantillaInvalida)(plantilla_invalida)
    app.exception_handler(NoAutenticado)(no_autenticado)
    for tipo_error, tipo_problema in _PROBLEMA_DE_CADA_ERROR.items():
        app.exception_handler(tipo_error)(_responder_con(tipo_problema))
    app.exception_handler(Exception)(error_interno)

    return app


# Errores que se responden siempre igual: solo cambia el tipo de problema.
_PROBLEMA_DE_CADA_ERROR: dict[type[Exception], TipoDeProblema] = {
    FaltaIfMatch: TipoDeProblema.FALTA_IF_MATCH,
    PlantillaNoEncontrada: TipoDeProblema.NO_ENCONTRADA,
    NotFoundError: TipoDeProblema.NO_ENCONTRADA,  # ruta que no existe
    PlantillaYaExiste: TipoDeProblema.CONFLICTO,
    LimiteDePlantillasAlcanzado: TipoDeProblema.LIMITE_ALCANZADO,
    IdempotencyAlreadyInProgressError: TipoDeProblema.PETICION_EN_CURSO,
    VersionDistinta: TipoDeProblema.VERSION_DISTINTA,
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
        headers=cabeceras,
    )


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
