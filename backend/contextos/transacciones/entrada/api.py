"""Lambda `finanzas-transacciones-api`: la API HTTP de transacciones.

Handler: `contextos.transacciones.entrada.api.handler`.

Solo traduce (CLAUDE.md 3.1): lee la petición (`peticion.py`), llama al caso de uso y
convierte el resultado o el error en la respuesta del contrato (`respuestas.py`). No hay
reglas de negocio aquí.

Observabilidad (CLAUDE.md 3.6) y privacidad (docs/producto.md):
- Logger: JSON con `correlation_id` (el `requestId` de API Gateway). Nunca se registra el
  evento (lleva importes, notas y el token en `Authorization`) ni la respuesta. Un rechazo
  de identidad deja un aviso con el motivo, sin el valor de ningún claim.
- Tracer: X-Ray, **sin** guardar la respuesta en la traza (`capture_response=False`).
- Metrics: `TransaccionesRegistradas`, solo cuando se registra de verdad (no en repeticiones).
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
from contextos.transacciones.dominio.errores import (
    TransaccionInvalida,
    TransaccionNoEncontrada,
    TransaccionYaExiste,
    VersionDistinta,
)
from contextos.transacciones.entrada import peticion
from contextos.transacciones.entrada.dependencias import PREFIJO_IDEMPOTENCIA, Dependencias
from contextos.transacciones.entrada.respuestas import (
    problema_de_validacion,
    ruta_de,
    transaccion_a_json,
)
from plataforma.cupo.entrada.cupo_http import instalar_cupo
from plataforma.trazas.entrada.trazador import trazador

# El servicio, en el código como en plantillas (ADR 0012, decisión 6): con los dos handlers en la
# misma sesión de pytest, por variable de entorno los dos loggers serían el mismo.

logger = Logger(service="transacciones")
tracer = trazador("transacciones")
metrics = Metrics(service="transacciones")


def crear_app(dependencias: Dependencias) -> APIGatewayHttpResolver:
    """Las rutas y los manejadores de errores, con las dependencias inyectadas."""
    app = APIGatewayHttpResolver()
    # ADR 0019: antes de cada ruta, el cupo diario de la persona (429 si se ha agotado).
    instalar_cupo(app, dependencias.cupo)

    def cabeceras() -> dict[str, str]:
        return cabeceras_en_minusculas(app.current_event.headers)

    def usuario_del_token() -> str:
        """El sub del access token que ha validado el authorizer JWT (ADR 0011).

        Nunca de una cabecera: la x-usuario-prueba de la etapa 2 ya no existe.
        """
        return usuario_de_claims(app.current_event.request_context.authorizer.jwt_claim)

    # --- Idempotencia del POST (CLAUDE.md 3.5) -------------------------------------------

    def registrar_sin_repeticiones(datos_peticion: dict[str, Any]) -> dict[str, Any]:
        """Lo que se guarda (24 h) es su resultado: el JSON de la transacción.

        Si lanza una excepción, Powertools no guarda nada: se puede corregir y reintentar.
        """
        cuerpo = datos_peticion["cuerpo"]
        comprobar_campos(
            cuerpo,
            peticion.CAMPOS_OBLIGATORIOS | {"id"},
            peticion.CAMPOS_OPCIONALES | peticion.CAMPOS_DE_ORIGEN,
        )
        origen, origen_id = peticion.origen_de_cuerpo(cuerpo)
        transaccion = dependencias.registrar.ejecutar(
            datos_peticion["usuario"],
            cuerpo["id"],
            peticion.datos_de_cuerpo(cuerpo),
            origen,
            origen_id,
        )
        metrics.add_metric(name="TransaccionesRegistradas", unit=MetricUnit.Count, value=1)
        return transaccion_a_json(transaccion)

    # Sin @ por el mismo motivo que los manejadores de errores (ver más abajo).
    registrar: Callable[..., dict[str, Any]] = idempotent_function(
        data_keyword_argument="datos_peticion",
        persistence_store=dependencias.persistencia_idempotencia,
        config=dependencias.config_idempotencia,
        key_prefix=PREFIJO_IDEMPOTENCIA,
    )(registrar_sin_repeticiones)

    # --- Rutas ---------------------------------------------------------------------------

    @app.get("/v1/transacciones")
    def listar_del_mes() -> Response[Any]:
        usuario = usuario_del_token()
        mes = peticion.mes_de_query(app.current_event.get_query_string_value("mes"))
        listado = dependencias.listar.ejecutar(
            usuario,
            mes,
            etiqueta=app.current_event.get_query_string_value("etiqueta"),
            metodo_pago=peticion.metodo_pago_de_query(
                app.current_event.get_query_string_value("metodoPago")
            ),
        )
        return _json(
            200,
            {
                "mes": str(mes),
                "transacciones": [transaccion_a_json(t) for t in listado.transacciones],
                "truncado": listado.truncado,
            },
        )

    @app.post("/v1/transacciones")
    def registrar_transaccion() -> Response[Any]:
        cabeceras_peticion = cabeceras()
        usuario = usuario_del_token()
        clave = clave_de_idempotencia(cabeceras_peticion)
        cuerpo = cuerpo_json(app.current_event.decoded_body)
        # Powertools usa el tiempo que le queda a la Lambda para caducar los "en curso".
        dependencias.config_idempotencia.register_lambda_context(app.lambda_context)
        creada = registrar(datos_peticion={"usuario": usuario, "clave": clave, "cuerpo": cuerpo})
        return _json(
            201,
            creada,
            ETag=etag(creada["version"]),
            Location=ruta_de(creada["fecha"], creada["id"]),
        )

    @app.get("/v1/transacciones/<fecha>/<id_>")
    def obtener_transaccion(fecha: str, id_: str) -> Response[Any]:
        usuario = usuario_del_token()
        transaccion = dependencias.obtener.ejecutar(
            usuario, peticion.fecha_de_ruta(fecha), peticion.id_de_ruta(id_)
        )
        return _json(200, transaccion_a_json(transaccion), ETag=etag(transaccion.version))

    @app.put("/v1/transacciones/<fecha>/<id_>")
    def editar_transaccion(fecha: str, id_: str) -> Response[Any]:
        cabeceras_peticion = cabeceras()
        usuario = usuario_del_token()
        version = version_esperada(cabeceras_peticion)
        fecha_ruta = peticion.fecha_de_ruta(fecha)
        id_ruta = peticion.id_de_ruta(id_)
        cuerpo = cuerpo_json(app.current_event.decoded_body)
        comprobar_campos(cuerpo, peticion.CAMPOS_OBLIGATORIOS, peticion.CAMPOS_OPCIONALES)

        editada = dependencias.editar.ejecutar(
            usuario, fecha_ruta, id_ruta, version, peticion.datos_de_cuerpo(cuerpo)
        )
        extra = {}
        if editada.fecha != fecha_ruta:  # se ha movido (ADR 0002)
            extra["Location"] = ruta_de(editada.fecha.isoformat(), editada.id)
        return _json(200, transaccion_a_json(editada), ETag=etag(editada.version), **extra)

    @app.delete("/v1/transacciones/<fecha>/<id_>")
    def eliminar_transaccion(fecha: str, id_: str) -> Response[Any]:
        cabeceras_peticion = cabeceras()
        usuario = usuario_del_token()
        version = version_esperada(cabeceras_peticion)
        dependencias.eliminar.ejecutar(
            usuario, peticion.fecha_de_ruta(fecha), peticion.id_de_ruta(id_), version
        )
        return Response(status_code=204)

    # --- Errores → problem+json ------------------------------------------------------------
    # Se registran llamando a exception_handler(...)(función) y no con @: el decorador de
    # Powertools no declara tipos y mypy --strict no deja que borre los de la función.
    # Powertools busca el manejador recorriendo las clases padre de la excepción (__mro__):
    # el de TransaccionInvalida atiende también EtiquetaInvalida.

    def peticion_invalida(error: PeticionInvalida) -> Response[Any]:
        return _problema(Problema(TipoDeProblema.VALIDACION, errores=error.errores))

    def transaccion_invalida(error: TransaccionInvalida) -> Response[Any]:
        return _problema(problema_de_validacion(error))

    def no_autenticado(error: NoAutenticado) -> Response[Any]:
        # El authorizer ya rechazó lo que no es un token válido: si se llega aquí, el token es
        # del pool pero no sirve (p. ej. un ID token). Solo el motivo, nunca el claim.
        logger.warning("Identidad rechazada", motivo=error.motivo)
        return _problema(Problema(TipoDeProblema.NO_AUTENTICADO))

    def error_interno(error: Exception) -> Response[Any]:
        # Al log, solo el tipo y el código (con el correlation_id), nunca la traza: la cadena de
        # excepciones de botocore puede llevar valores (H-09). Al cliente, un 500 genérico.
        logger.error("Error no previsto", extra=resumen_del_error(error))
        return _problema(Problema(TipoDeProblema.ERROR_INTERNO))

    app.exception_handler(PeticionInvalida)(peticion_invalida)
    app.exception_handler(TransaccionInvalida)(transaccion_invalida)
    app.exception_handler(NoAutenticado)(no_autenticado)
    for tipo_error, tipo_problema in _PROBLEMA_DE_CADA_ERROR.items():
        app.exception_handler(tipo_error)(_responder_con(tipo_problema))
    # Powertools no aplica el manejador de Exception a una ruta inexistente (usa el de
    # NotFoundError, que está en la tabla).
    app.exception_handler(Exception)(error_interno)

    return app


# Errores que se responden siempre igual: solo cambia el tipo de problema.
_PROBLEMA_DE_CADA_ERROR: dict[type[Exception], TipoDeProblema] = {
    FaltaIfMatch: TipoDeProblema.FALTA_IF_MATCH,
    TransaccionNoEncontrada: TipoDeProblema.NO_ENCONTRADA,
    NotFoundError: TipoDeProblema.NO_ENCONTRADA,  # ruta que no existe
    TransaccionYaExiste: TipoDeProblema.CONFLICTO,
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
    # Se serializa aquí, y no se deja a Powertools: Powertools solo convierte el cuerpo a JSON
    # cuando el content-type es application/json, y no con application/problem+json.
    return json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":"))


@cache
def _app() -> APIGatewayHttpResolver:
    """Una sola vez por entorno de ejecución (arranque en frío): clientes y adaptadores se
    reutilizan entre invocaciones."""
    # Las versiones reales del runtime (boto3) y de la capa (Powertools), para compararlas
    # con las de desarrollo (ADR 0010). Solo en el arranque en frío: una línea por entorno.
    logger.info(
        "Arranque en frío",
        boto3=boto3.__version__,
        botocore=botocore.__version__,
        powertools=powertools_version,
    )
    # El correlation_id de cada petición se guarda en los ítems (ADR 0015).
    return crear_app(Dependencias.desde_entorno(correlacion=logger.get_correlation_id))


@logger.inject_lambda_context(
    correlation_id_path=correlation_paths.API_GATEWAY_HTTP, log_event=False
)
@tracer.capture_lambda_handler(capture_response=False)
@metrics.log_metrics
def handler(event: dict[str, Any], context: LambdaContext) -> dict[str, Any]:
    return sin_cache(_app().resolve(event, context))
