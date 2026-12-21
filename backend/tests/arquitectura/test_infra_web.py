"""Fitness functions de la web y la API en `infra/` (ADR 0035): FF-22, FF-23 y FF-25.

- FF-22: la CSP de CloudFront no se relaja y HSTS sigue presente (ADR 0013, 0014 y 0034).
- FF-23: toda cabecera y método del contrato está en el CORS de `infra/apigateway/cors.json`
  (auditoría H-01: faltaba `if-none-match` y no se podía crear un presupuesto desde la web; ni
  moto ni `apiFalsa.ts` simulan CORS).
- FF-25: `infra/apigateway/stage.json` (H-16) fija el throttling del ADR 0019 y unos logs de acceso
  sin IP ni `sub`.
"""

import copy
import json
import re
from typing import Any

import pytest

from tests.arquitectura.analisis import CONTRATOS, INFRA, leer_json, leer_yaml

Documento = dict[str, Any]

# --- FF-22 ---------------------------------------------------------------------------------


def directivas(csp: str) -> dict[str, list[str]]:
    resultado: dict[str, list[str]] = {}
    for trozo in csp.split(";"):
        partes = trozo.split()
        if partes:
            resultado[partes[0]] = partes[1:]
    return resultado


def problemas_de_cabeceras(politica: Documento) -> list[str]:
    seguridad = politica.get("SecurityHeadersConfig", {})
    csp = seguridad.get("ContentSecurityPolicy", {}).get("ContentSecurityPolicy", "")
    directivas_csp = directivas(csp)
    problemas = []
    if directivas_csp.get("default-src") != ["'none'"]:
        problemas.append("default-src debe ser 'none'")
    if "frame-ancestors" not in directivas_csp:
        problemas.append("falta frame-ancestors")
    if directivas_csp.get("style-src") != ["'self'"]:
        problemas.append("style-src debe ser solo 'self' (sin 'unsafe-inline')")
    for nombre, valores in directivas_csp.items():
        inseguros = [v for v in valores if v.startswith("'unsafe-")]
        if inseguros:
            problemas.append(f"{nombre} lleva {inseguros}")
    hsts = seguridad.get("StrictTransportSecurity", {})
    if not hsts or int(hsts.get("AccessControlMaxAgeSec", 0)) <= 0:
        problemas.append("falta StrictTransportSecurity con una edad máxima")
    return problemas


def test_la_csp_y_hsts_de_cloudfront_no_se_relajan() -> None:
    """FF-22 (ADR 0013, 0014 y 0034): la CSP estricta y HSTS siguen como están."""
    politica = leer_json(INFRA / "cloudfront" / "cabeceras-seguridad.json")

    assert problemas_de_cabeceras(politica) == []


def _politica(csp: str, hsts: bool = True) -> Documento:
    seguridad: Documento = {"ContentSecurityPolicy": {"ContentSecurityPolicy": csp}}
    if hsts:
        seguridad["StrictTransportSecurity"] = {"AccessControlMaxAgeSec": 31536000}
    return {"SecurityHeadersConfig": seguridad}


CSP_BUENA = "default-src 'none'; script-src 'self'; style-src 'self'; frame-ancestors 'none'"
STYLE_INSEGURO = "style-src 'self' 'unsafe-inline'"
SCRIPT_INSEGURO = "script-src 'self' 'unsafe-eval'"


def test_el_comprobador_de_csp_admite_una_politica_estricta() -> None:
    assert problemas_de_cabeceras(_politica(CSP_BUENA)) == []


@pytest.mark.parametrize(
    ("caso", "csp"),
    [
        ("style-src con unsafe-inline", CSP_BUENA.replace("style-src 'self'", STYLE_INSEGURO)),
        ("script-src con unsafe-eval", CSP_BUENA.replace("script-src 'self'", SCRIPT_INSEGURO)),
        ("sin default-src", CSP_BUENA.replace("default-src 'none'; ", "")),
        ("default-src abierto", CSP_BUENA.replace("default-src 'none'", "default-src 'self'")),
        ("sin frame-ancestors", CSP_BUENA.replace("; frame-ancestors 'none'", "")),
        ("sin style-src", CSP_BUENA.replace("style-src 'self'; ", "")),
    ],
)
def test_el_comprobador_de_csp_detecta_una_politica_relajada(caso: str, csp: str) -> None:
    assert problemas_de_cabeceras(_politica(csp)), caso


def test_el_comprobador_de_csp_detecta_que_falta_hsts() -> None:
    assert problemas_de_cabeceras(_politica(CSP_BUENA, hsts=False)) == [
        "falta StrictTransportSecurity con una edad máxima"
    ]


# --- FF-23 ---------------------------------------------------------------------------------

METODOS = {"get", "post", "put", "delete", "patch"}
SIEMPRE_PERMITIDAS = {"authorization", "content-type"}
RESPUESTAS_QUE_LEE_EL_FRONTEND = {"etag", "location"}


def _resolver(openapi: Documento, parametro: Documento) -> Documento:
    if "$ref" in parametro:
        return dict(openapi["components"]["parameters"][parametro["$ref"].split("/")[-1]])
    return parametro


def cabeceras_del_contrato(openapi: Documento) -> tuple[set[str], set[str], set[str]]:
    """(cabeceras de petición, cabeceras de respuesta, métodos), todo en minúsculas salvo los
    métodos (mayúsculas)."""
    de_peticion: set[str] = set()
    de_respuesta: set[str] = set()
    metodos: set[str] = set()
    for item in openapi["paths"].values():
        comunes = item.get("parameters", [])
        for metodo, operacion in item.items():
            if metodo not in METODOS:
                continue
            metodos.add(metodo.upper())
            for parametro in [*comunes, *operacion.get("parameters", [])]:
                resuelto = _resolver(openapi, parametro)
                if resuelto.get("in") == "header":
                    de_peticion.add(str(resuelto["name"]).lower())
            for respuesta in operacion.get("responses", {}).values():
                de_respuesta |= {h.lower() for h in respuesta.get("headers", {})}
    return de_peticion, de_respuesta, metodos


def problemas_de_cors(openapi: Documento, cors: Documento) -> list[str]:
    de_peticion, de_respuesta, metodos = cabeceras_del_contrato(openapi)
    permitidas = {str(h).lower() for h in cors.get("AllowHeaders", [])}
    expuestas = {str(h).lower() for h in cors.get("ExposeHeaders", [])}
    permitidos = {str(m).upper() for m in cors.get("AllowMethods", [])}
    problemas = [
        f"AllowHeaders no incluye {cabecera}"
        for cabecera in sorted((de_peticion | SIEMPRE_PERMITIDAS) - permitidas)
    ]
    problemas += [
        f"ExposeHeaders no incluye {cabecera}"
        for cabecera in sorted((de_respuesta & RESPUESTAS_QUE_LEE_EL_FRONTEND) - expuestas)
    ]
    problemas += [f"AllowMethods no incluye {m}" for m in sorted(metodos - permitidos)]
    return problemas


def test_el_cors_de_la_api_cubre_las_cabeceras_y_metodos_del_contrato() -> None:
    """FF-23 (auditoría H-01): cada cabecera de petición del contrato en `AllowHeaders`, `ETag`
    y `Location` en `ExposeHeaders` y cada método en `AllowMethods`."""
    openapi = leer_yaml(CONTRATOS / "api" / "openapi.yaml")
    cors = leer_json(INFRA / "apigateway" / "cors.json")

    assert problemas_de_cors(openapi, cors) == []


def _contrato(parametros: list[str], respuesta: dict[str, Any] | None = None) -> Documento:
    return {
        "paths": {
            "/v1/a": {
                "put": {
                    "parameters": [{"name": n, "in": "header"} for n in parametros],
                    "responses": {"200": {"headers": respuesta or {}}},
                }
            }
        }
    }


CORS_BUENO: Documento = {
    "AllowHeaders": ["authorization", "content-type", "if-match"],
    "AllowMethods": ["PUT"],
    "ExposeHeaders": ["etag", "location"],
}


def test_el_comprobador_de_cors_detecta_if_none_match_ausente() -> None:
    """El caso real de H-01."""
    contrato = _contrato(["If-Match", "If-None-Match"])

    assert problemas_de_cors(contrato, CORS_BUENO) == ["AllowHeaders no incluye if-none-match"]


def test_el_comprobador_de_cors_no_distingue_mayusculas_de_minusculas() -> None:
    mayusculas = ["Authorization", "CONTENT-TYPE", "If-Match"]
    cors = copy.deepcopy(CORS_BUENO) | {"AllowHeaders": mayusculas}

    assert problemas_de_cors(_contrato(["if-match"]), cors) == []


def test_el_comprobador_de_cors_exige_authorization_y_content_type_siempre() -> None:
    cors = copy.deepcopy(CORS_BUENO) | {"AllowHeaders": []}

    assert problemas_de_cors(_contrato([]), cors) == [
        "AllowHeaders no incluye authorization",
        "AllowHeaders no incluye content-type",
    ]


def test_el_comprobador_de_cors_detecta_un_etag_de_respuesta_sin_exponer() -> None:
    cors = copy.deepcopy(CORS_BUENO) | {"ExposeHeaders": ["location"]}

    assert problemas_de_cors(_contrato(["If-Match"], {"ETag": {}}), cors) == [
        "ExposeHeaders no incluye etag"
    ]


def test_el_comprobador_de_cors_detecta_un_metodo_sin_permitir() -> None:
    cors = copy.deepcopy(CORS_BUENO) | {"AllowMethods": ["GET"]}

    assert problemas_de_cors(_contrato(["If-Match"]), cors) == ["AllowMethods no incluye PUT"]


def test_el_comprobador_de_cors_lee_las_cabeceras_comunes_de_la_ruta_y_las_referencias() -> None:
    contrato = {
        "components": {"parameters": {"X": {"name": "X-Cosa", "in": "header"}}},
        "paths": {
            "/v1/a": {
                "parameters": [{"$ref": "#/components/parameters/X"}],
                "get": {"responses": {}},
            }
        },
    }

    assert "AllowHeaders no incluye x-cosa" in problemas_de_cors(contrato, CORS_BUENO)


# --- FF-25 ---------------------------------------------------------------------------------

RUTA_STAGE = INFRA / "apigateway" / "stage.json"
CLAVES_DEL_STAGE = {"DefaultRouteSettings", "RouteSettings", "AccessLogSettings"}


def rutas_get_del_contrato(openapi: Documento) -> set[str]:
    return {f"GET {ruta}" for ruta, item in openapi["paths"].items() if "get" in item}


def _throttling(ajustes: Documento) -> tuple[Any, Any]:
    return ajustes.get("ThrottlingRateLimit"), ajustes.get("ThrottlingBurstLimit")


def _formato_a_json(formato: str) -> Any:
    """Cambia cada variable `$context.x` por un número: así el formato, que mezcla textos y
    valores sin comillas (`"status":$context.status`), debe ser JSON válido."""
    return json.loads(re.sub(r"\$context\.[A-Za-z0-9_.]+", "1", formato))


def problemas_de_stage(stage: Documento, rutas_get: set[str]) -> list[str]:
    problemas = []
    if set(stage) != CLAVES_DEL_STAGE:
        problemas.append(f"las claves deben ser exactamente {sorted(CLAVES_DEL_STAGE)}")
    por_defecto = stage.get("DefaultRouteSettings", {})
    rutas = stage.get("RouteSettings", {})
    if _throttling(por_defecto) != (1, 5):
        problemas.append("DefaultRouteSettings debe ser 1 rps y ráfaga 5 (ADR 0019)")
    for ruta in sorted(rutas_get - set(rutas)):
        problemas.append(f"falta el ajuste de {ruta} (5 / 10)")
    for ruta in sorted(set(rutas) - rutas_get):
        problemas.append(f"{ruta}: no es un GET del contrato (ajuste huérfano o ruta de escritura)")
    for ruta in sorted(set(rutas) & rutas_get):
        if _throttling(rutas[ruta]) != (5, 10):
            problemas.append(f"{ruta} debe ser 5 rps y ráfaga 10 (ADR 0019)")
    ajustes = [por_defecto, *rutas.values()]
    if any(a.get("DetailedMetricsEnabled") is True for a in ajustes):
        problemas.append("DetailedMetricsEnabled debe ser false o faltar (se cobra, ADR 0019)")
    formato = stage.get("AccessLogSettings", {}).get("Format")
    if not isinstance(formato, str):
        problemas.append("falta AccessLogSettings.Format")
    else:
        for prohibido in ("$context.identity.", "$context.authorizer."):
            if prohibido in formato:
                problemas.append(f"el formato de logs lleva {prohibido} (IP, agente o sub)")
        try:
            _formato_a_json(formato)
        except ValueError:
            problemas.append("AccessLogSettings.Format no es JSON válido")
    return problemas


def test_el_stage_fija_el_throttling_y_los_logs_sin_datos_personales() -> None:
    """FF-25 (ADR 0019, H-16): 1/5 por defecto, 5/10 en cada GET del contrato, sin métricas
    detalladas y logs de acceso sin IP ni `sub`."""
    if not RUTA_STAGE.exists():
        pytest.fail(
            "Falta infra/apigateway/stage.json (H-16): el hilo principal lo genera con "
            "`aws apigatewayv2 get-stage` (plan, sección 10.1) y el implementador lo guarda."
        )
    openapi = leer_yaml(CONTRATOS / "api" / "openapi.yaml")
    rutas = rutas_get_del_contrato(openapi)

    # Mejora 05: los dos GET nuevos de portabilidad (exportación e importación) suben de 15 a 17.
    assert len(rutas) == 17
    nuevas = {"GET /v1/portabilidad/exportaciones/{id}", "GET /v1/portabilidad/importaciones/{id}"}
    assert rutas >= nuevas
    assert problemas_de_stage(leer_json(RUTA_STAGE), rutas) == []


RUTAS = {"GET /v1/a", "GET /v1/b/{id}"}
FORMATO = (
    '{"requestId":"$context.requestId","status":$context.status,'
    '"latencyMs":$context.responseLatency}'
)


def _stage_bueno() -> Documento:
    lectura = {
        "DetailedMetricsEnabled": False,
        "ThrottlingBurstLimit": 10,
        "ThrottlingRateLimit": 5.0,
    }
    return {
        "DefaultRouteSettings": {
            "DetailedMetricsEnabled": False,
            "ThrottlingBurstLimit": 5,
            "ThrottlingRateLimit": 1.0,
        },
        "RouteSettings": {ruta: dict(lectura) for ruta in RUTAS},
        "AccessLogSettings": {"DestinationArn": "arn", "Format": FORMATO},
    }


def test_el_comprobador_del_stage_admite_el_formato_real() -> None:
    assert problemas_de_stage(_stage_bueno(), RUTAS) == []


def test_el_comprobador_del_stage_trata_5_y_5_0_como_el_mismo_numero() -> None:
    stage = _stage_bueno()
    stage["RouteSettings"]["GET /v1/a"]["ThrottlingRateLimit"] = 5

    assert problemas_de_stage(stage, RUTAS) == []


def test_el_comprobador_del_stage_cuenta_la_ausencia_de_metricas_detalladas_como_false() -> None:
    stage = _stage_bueno()
    del stage["DefaultRouteSettings"]["DetailedMetricsEnabled"]

    assert problemas_de_stage(stage, RUTAS) == []


def test_el_comprobador_del_stage_detecta_un_get_sin_su_ajuste() -> None:
    stage = _stage_bueno()
    del stage["RouteSettings"]["GET /v1/b/{id}"]

    assert problemas_de_stage(stage, RUTAS) == ["falta el ajuste de GET /v1/b/{id} (5 / 10)"]


def test_el_comprobador_del_stage_detecta_un_ajuste_huerfano_o_de_escritura() -> None:
    stage = _stage_bueno()
    stage["RouteSettings"]["POST /v1/a"] = {"ThrottlingRateLimit": 5, "ThrottlingBurstLimit": 10}

    assert problemas_de_stage(stage, RUTAS) == [
        "POST /v1/a: no es un GET del contrato (ajuste huérfano o ruta de escritura)"
    ]


def test_el_comprobador_del_stage_detecta_un_techo_cambiado() -> None:
    stage = _stage_bueno()
    stage["RouteSettings"]["GET /v1/a"] = {"ThrottlingRateLimit": 50, "ThrottlingBurstLimit": 100}

    assert problemas_de_stage(stage, RUTAS) == ["GET /v1/a debe ser 5 rps y ráfaga 10 (ADR 0019)"]


def test_el_comprobador_del_stage_detecta_un_techo_por_defecto_distinto() -> None:
    stage = _stage_bueno()
    stage["DefaultRouteSettings"]["ThrottlingRateLimit"] = 10.0

    assert problemas_de_stage(stage, RUTAS) == [
        "DefaultRouteSettings debe ser 1 rps y ráfaga 5 (ADR 0019)"
    ]


def test_el_comprobador_del_stage_detecta_metricas_detalladas_en_cualquier_sitio() -> None:
    en_ruta = _stage_bueno()
    en_ruta["RouteSettings"]["GET /v1/a"]["DetailedMetricsEnabled"] = True
    por_defecto = _stage_bueno()
    por_defecto["DefaultRouteSettings"]["DetailedMetricsEnabled"] = True

    assert len(problemas_de_stage(en_ruta, RUTAS)) == 1
    assert len(problemas_de_stage(por_defecto, RUTAS)) == 1


@pytest.mark.parametrize(
    "variable",
    ["$context.identity.sourceIp", "$context.identity.userAgent", "$context.authorizer.claims.sub"],
)
def test_el_comprobador_del_stage_detecta_ip_agente_o_sub_en_los_logs(variable: str) -> None:
    stage = _stage_bueno()
    stage["AccessLogSettings"]["Format"] = FORMATO[:-1] + f',"x":"{variable}"' + "}"

    assert len(problemas_de_stage(stage, RUTAS)) == 1


def test_el_comprobador_del_stage_detecta_un_formato_que_no_es_json() -> None:
    stage = _stage_bueno()
    stage["AccessLogSettings"]["Format"] = "$context.requestId $context.status"

    assert problemas_de_stage(stage, RUTAS) == ["AccessLogSettings.Format no es JSON válido"]


def test_el_comprobador_del_stage_detecta_claves_de_mas_o_de_menos() -> None:
    de_mas = _stage_bueno() | {"StageVariables": {}}
    de_menos = _stage_bueno()
    del de_menos["AccessLogSettings"]

    assert problemas_de_stage(de_mas, RUTAS)
    assert problemas_de_stage(de_menos, RUTAS)
