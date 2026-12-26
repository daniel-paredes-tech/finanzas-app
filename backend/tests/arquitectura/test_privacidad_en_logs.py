"""Fitness functions de privacidad en logs y trazas (ADR 0035): FF-18 y FF-26.

CLAUDE.md 4, "Datos de otras personas": los datos financieros no se registran en logs.
- FF-18: todo `inject_lambda_context` lleva `log_event=False` EXPLÍCITO (sin el argumento, basta
  que alguien ponga `POWERTOOLS_LOGGER_LOG_EVENT` para volcar el evento con el token; auditoría
  H-10) y todo `capture_lambda_handler` y `capture_method` lleva `capture_response=False`
  (por defecto es `True`: la respuesta iría a X-Ray).
- FF-26: ningún `logger.exception` en `entrada/`: la cadena de excepciones de botocore puede
  llevar claves o valores. Se registra el resumen del error (auditoría H-09).
- FF-31: nadie crea un `Tracer` a mano, solo `plataforma/trazas` (`trazador`): el SDK de X-Ray
  guardaría las claves de S3, que empiezan por el `sub` (ADR 0042).
"""

import ast

from tests.arquitectura.analisis import (
    BACKEND,
    CONTEXTOS,
    PLATAFORMA,
    archivos_python,
    codigo_de_produccion,
    relativo,
)

# decorador -> argumento que debe ser el literal False
OBLIGATORIOS = {
    "inject_lambda_context": "log_event",
    "capture_lambda_handler": "capture_response",
    "capture_method": "capture_response",
}


def _nombre_del_decorador(decorador: ast.expr) -> str | None:
    llamado = decorador.func if isinstance(decorador, ast.Call) else decorador
    return llamado.attr if isinstance(llamado, ast.Attribute) else None


def decoradores_sin_privacidad(codigo: str) -> list[str]:
    """Descripción de cada decorador de Powertools que no fija su argumento a `False`."""
    problemas = []
    for nodo in ast.walk(ast.parse(codigo)):
        if not isinstance(nodo, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        for decorador in nodo.decorator_list:
            nombre = _nombre_del_decorador(decorador)
            if nombre not in OBLIGATORIOS:
                continue
            argumento = OBLIGATORIOS[nombre]
            valores = (
                {k.arg: k.value for k in decorador.keywords}
                if isinstance(decorador, ast.Call)
                else {}
            )
            valor = valores.get(argumento)
            if not (isinstance(valor, ast.Constant) and valor.value is False):
                problemas.append(f"{nodo.name}: @{nombre} sin {argumento}=False explícito")
    return problemas


def _carpetas_de_entrada() -> list[str]:
    return [
        relativo(archivo)
        for carpeta in sorted(CONTEXTOS.glob("*/entrada")) + sorted(PLATAFORMA.glob("*/entrada"))
        for archivo in archivos_python(carpeta)
    ]


def _leer(ruta: str) -> str:
    return (BACKEND / ruta).read_text(encoding="utf-8")


def test_los_decoradores_de_powertools_no_registran_eventos_ni_respuestas() -> None:
    """FF-18 (privacidad; ADR 0008): `log_event=False` y `capture_response=False` explícitos."""
    rutas = _carpetas_de_entrada()
    assert len(rutas) > 40
    problemas = [
        f"{ruta}: {problema}"
        for ruta in rutas
        for problema in decoradores_sin_privacidad(_leer(ruta))
    ]

    assert not problemas, "\n".join(problemas)


def test_el_comprobador_detecta_log_event_verdadero() -> None:
    codigo = "@logger.inject_lambda_context(log_event=True)\ndef handler(e, c): ...\n"

    assert decoradores_sin_privacidad(codigo) == [
        "handler: @inject_lambda_context sin log_event=False explícito"
    ]


def test_el_comprobador_detecta_la_falta_de_log_event() -> None:
    codigo = (
        "@logger.inject_lambda_context(correlation_id_path=correlation_paths.API_GATEWAY_HTTP)\n"
        "def handler(e, c): ...\n"
    )

    assert len(decoradores_sin_privacidad(codigo)) == 1


def test_el_comprobador_detecta_el_decorador_sin_parentesis() -> None:
    logger_sin = "@logger.inject_lambda_context\ndef h(e, c): ...\n"
    tracer_sin = "@tracer.capture_lambda_handler\ndef h(e, c): ...\n"

    assert len(decoradores_sin_privacidad(logger_sin)) == 1
    assert len(decoradores_sin_privacidad(tracer_sin)) == 1


def test_el_comprobador_detecta_capture_response_por_defecto() -> None:
    sin_argumentos = "@tracer.capture_lambda_handler()\ndef h(e, c): ...\n"
    verdadero = (
        "class C:\n    @tracer.capture_method(capture_response=True)\n    def m(self): ...\n"
    )

    assert len(decoradores_sin_privacidad(sin_argumentos)) == 1
    assert len(decoradores_sin_privacidad(verdadero)) == 1


def test_el_comprobador_admite_lo_explicito() -> None:
    codigo = (
        "@logger.inject_lambda_context(correlation_id_path='x', log_event=False)\n"
        "@tracer.capture_lambda_handler(capture_response=False)\n"
        "@metrics.log_metrics\n"
        "def handler(e, c): ...\n"
        "@tracer.capture_method(capture_response=False)\n"
        "def otro(): ...\n"
    )

    assert decoradores_sin_privacidad(codigo) == []


# --- FF-26 ---------------------------------------------------------------------------------


METODOS_DE_LOG = {"debug", "info", "warning", "warn", "error", "critical", "fatal", "log"}


def _exc_info_verdadero(llamada: ast.Call) -> bool:
    """`exc_info=` con cualquier valor que no sea el literal falso (False, 0 o None)."""
    for palabra in llamada.keywords:
        if palabra.arg == "exc_info":
            falso = isinstance(palabra.value, ast.Constant) and not palabra.value.value
            return not falso
    return False


def lineas_con_logger_exception(codigo: str) -> list[int]:
    """Líneas con `<cualquier nombre>.exception(...)` o con una llamada de log con `exc_info`
    verdadero (`exc_info=True`, `=1`, `=error`...). `exc_info=False` se permite."""
    lineas = set()
    for nodo in ast.walk(ast.parse(codigo)):
        if not (isinstance(nodo, ast.Call) and isinstance(nodo.func, ast.Attribute)):
            continue
        metodo = nodo.func.attr
        if metodo == "exception" or (metodo in METODOS_DE_LOG and _exc_info_verdadero(nodo)):
            lineas.add(nodo.lineno)
    return sorted(lineas)


def test_ninguna_entrada_registra_la_traza_de_una_excepcion() -> None:
    """FF-26 (auditoría H-09): `logger.error(..., extra=resumen_del_error(e))`, no la traza."""
    rutas = _carpetas_de_entrada()
    assert len(rutas) > 40
    problemas = [
        f"{ruta}:{linea}: .exception o exc_info (usa logger.error con resumen_del_error)"
        for ruta in rutas
        for linea in lineas_con_logger_exception(_leer(ruta))
    ]

    assert not problemas, "\n".join(problemas)


def test_el_comprobador_de_logger_exception_detecta_el_uso() -> None:
    codigo = (
        "def f() -> None:\n    try:\n        pass\n"
        "    except Exception:\n        logger.exception('x')\n"
    )

    assert lineas_con_logger_exception(codigo) == [5]


def test_el_comprobador_detecta_exception_sobre_cualquier_nombre() -> None:
    assert lineas_con_logger_exception("logging.exception('x')\n") == [1]
    assert lineas_con_logger_exception("log.exception('x')\n") == [1]
    assert lineas_con_logger_exception("self._logger.exception('x')\n") == [1]


def test_el_comprobador_detecta_exc_info_verdadero() -> None:
    assert lineas_con_logger_exception("logger.error('x', exc_info=True)\n") == [1]
    assert lineas_con_logger_exception("logger.warning('x', exc_info=1)\n") == [1]
    assert lineas_con_logger_exception("logger.error('x', exc_info=error)\n") == [1]
    assert lineas_con_logger_exception("log.info('x', exc_info=sys.exc_info())\n") == [1]
    assert lineas_con_logger_exception("logger.critical('x', exc_info=(a, b, c))\n") == [1]


def test_el_comprobador_admite_exc_info_falso() -> None:
    assert lineas_con_logger_exception("logger.error('x', exc_info=False)\n") == []
    assert lineas_con_logger_exception("logger.error('x', exc_info=0)\n") == []
    assert lineas_con_logger_exception("logger.error('x', exc_info=None)\n") == []


def test_el_comprobador_de_logger_exception_admite_logger_error_con_resumen() -> None:
    codigo = (
        "def f(e):\n    logger.error('x', extra=resumen_del_error(e))\n    logger.warning('y')\n"
    )

    assert lineas_con_logger_exception(codigo) == []


# --- FF-31 ---------------------------------------------------------------------------------

UNICO_CON_TRACER = "plataforma/trazas/entrada/trazador.py"


def crea_un_tracer(codigo: str) -> bool:
    """True si llama a `Tracer(...)`, con o sin el módulo delante."""
    return any(
        isinstance(nodo, ast.Call)
        and (
            (isinstance(nodo.func, ast.Name) and nodo.func.id == "Tracer")
            or (isinstance(nodo.func, ast.Attribute) and nodo.func.attr == "Tracer")
        )
        for nodo in ast.walk(ast.parse(codigo))
    )


def test_solo_el_trazador_comun_crea_un_tracer() -> None:
    """FF-31 (privacidad; ADR 0042): las claves de S3 llevan el `sub` y no van a X-Ray."""
    con_tracer = [
        relativo(r) for r in codigo_de_produccion() if crea_un_tracer(r.read_text(encoding="utf-8"))
    ]
    assert con_tracer == [UNICO_CON_TRACER]


def test_ff_31_detecta_un_tracer_a_mano() -> None:
    assert crea_un_tracer('tracer = Tracer(service="x")')
    assert crea_un_tracer('tracer = powertools.Tracer(service="x")')
    assert not crea_un_tracer('tracer = trazador("x")')
