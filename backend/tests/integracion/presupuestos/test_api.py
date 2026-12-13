"""Tests del handler `finanzas-presupuestos-api` con eventos HTTP API y moto.

Cada respuesta se valida además contra contratos/api/openapi.yaml.
"""

import io
import logging
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from contextos.presupuestos.entrada import api
from tests.integracion.eventos_http import TOKEN, USUARIO, Respuesta, claims_de_acceso

Llamar = Callable[..., Respuesta]
Errores = Callable[[str, Any], list[str]]

RUTA = "/v1/presupuestos/OCIO"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
CREAR = {"If-None-Match": "*"}


def definir(
    llamar: Llamar, cabeceras: dict[str, str], limite: Any = 20000, **opc: Any
) -> Respuesta:
    return llamar(
        "PUT",
        opc.pop("ruta", RUTA),
        cuerpo={"limiteMensualCentimos": limite},
        cabeceras=cabeceras,
        **opc,
    )


def es_problema(respuesta: Respuesta, errores_de_esquema: Errores, status: int, tipo: str) -> bool:
    assert respuesta.cabeceras["content-type"] == "application/problem+json"
    assert errores_de_esquema("Problema", respuesta.cuerpo) == []
    return bool(
        respuesta.status == status
        and respuesta.cuerpo["status"] == status
        and respuesta.cuerpo["type"] == f"urn:finanzas:problema:{tipo}"
    )


# --- Crear (If-None-Match: *) --------------------------------------------------------------


def test_crear(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = definir(llamar, CREAR)

    assert respuesta.status == 201
    assert errores_de_esquema("Presupuesto", respuesta.cuerpo) == []
    assert respuesta.cuerpo["limiteMensualCentimos"] == 20000
    assert respuesta.cabeceras["etag"] == '"1"'
    assert respuesta.cabeceras["location"] == RUTA


def test_las_respuestas_no_se_guardan_en_cache(llamar: Llamar) -> None:
    """Mantenimiento 01: con datos (200 y 201) y con error (404), `Cache-Control: no-store`."""
    assert definir(llamar, CREAR).cabeceras["cache-control"] == "no-store"
    assert llamar("GET", RUTA).cabeceras["cache-control"] == "no-store"
    assert llamar("GET", "/v1/presupuestos/ROPA").cabeceras["cache-control"] == "no-store"


def test_crear_dos_veces_es_412_y_no_cambia_nada(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    definir(llamar, CREAR)

    repetida = definir(llamar, CREAR, limite=5)

    assert es_problema(repetida, errores_de_esquema, 412, "version-distinta")
    assert llamar("GET", RUTA).cuerpo["limiteMensualCentimos"] == 20000


@pytest.mark.parametrize(
    ("cabeceras", "campo"),
    [
        ({"If-None-Match": '"1"'}, "If-None-Match"),
        ({"If-None-Match": "*", "If-Match": '"1"'}, "If-None-Match"),
        ({"If-Match": "*"}, "If-Match"),
    ],
)
def test_cabeceras_invalidas_son_400(
    llamar: Llamar, errores_de_esquema: Errores, cabeceras: dict[str, str], campo: str
) -> None:
    respuesta = definir(llamar, cabeceras)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert [e["campo"] for e in respuesta.cuerpo["errores"]] == [campo]


def test_sin_ninguna_condicion_es_428(llamar: Llamar, errores_de_esquema: Errores) -> None:
    assert es_problema(definir(llamar, {}), errores_de_esquema, 428, "falta-if-match")


@pytest.mark.parametrize(
    ("cuerpo", "campo"),
    [
        ({"limiteMensualCentimos": 0}, "limiteMensualCentimos"),
        ({"limiteMensualCentimos": 12.5}, "limiteMensualCentimos"),
        ({"limiteMensualCentimos": "200"}, "limiteMensualCentimos"),
        ({"limiteMensualCentimos": True}, "limiteMensualCentimos"),
        ({}, "limiteMensualCentimos"),
        ({"limiteMensualCentimos": 200, "categoria": "OCIO"}, "categoria"),
    ],
)
def test_cuerpos_invalidos_son_400(
    llamar: Llamar, errores_de_esquema: Errores, cuerpo: dict[str, Any], campo: str
) -> None:
    respuesta = llamar("PUT", RUTA, cuerpo=cuerpo, cabeceras=CREAR)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert [e["campo"] for e in respuesta.cuerpo["errores"]] == [campo]


@pytest.mark.parametrize("categoria", ["NOMINA", "ocio", "OCIO%23x", "X" * 200])
def test_una_categoria_que_no_es_de_gasto_es_400(
    llamar: Llamar, errores_de_esquema: Errores, categoria: str
) -> None:
    respuesta = definir(llamar, CREAR, ruta=f"/v1/presupuestos/{categoria}")

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")


# --- Cambiar (If-Match) ------------------------------------------------------------------


def test_cambiar_con_el_etag_actual(llamar: Llamar, errores_de_esquema: Errores) -> None:
    definir(llamar, CREAR)

    respuesta = definir(llamar, {"If-Match": '"1"'}, limite=5000)

    assert respuesta.status == 200
    assert errores_de_esquema("Presupuesto", respuesta.cuerpo) == []
    assert (respuesta.cuerpo["limiteMensualCentimos"], respuesta.cabeceras["etag"]) == (5000, '"2"')


def test_cambiar_con_un_etag_viejo_es_412(llamar: Llamar, errores_de_esquema: Errores) -> None:
    definir(llamar, CREAR)
    definir(llamar, {"If-Match": '"1"'}, limite=5000)

    viejo = definir(llamar, {"If-Match": '"1"'}, limite=7000)

    assert es_problema(viejo, errores_de_esquema, 412, "version-distinta")
    assert llamar("GET", RUTA).cuerpo["limiteMensualCentimos"] == 5000


def test_cambiar_lo_que_no_existe_es_404(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = definir(llamar, {"If-Match": '"1"'})

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")


# --- Leer y eliminar ---------------------------------------------------------------------


def test_listar_y_obtener(llamar: Llamar, errores_de_esquema: Errores) -> None:
    assert llamar("GET", "/v1/presupuestos").cuerpo == {"presupuestos": []}
    definir(llamar, CREAR)
    definir(llamar, CREAR, ruta="/v1/presupuestos/ALIMENTACION", limite=40000)

    listado = llamar("GET", "/v1/presupuestos")
    uno = llamar("GET", RUTA)

    assert errores_de_esquema("ListaDePresupuestos", listado.cuerpo) == []
    assert [p["categoria"] for p in listado.cuerpo["presupuestos"]] == ["ALIMENTACION", "OCIO"]
    assert (uno.status, uno.cabeceras["etag"]) == (200, '"1"')


def test_obtener_lo_que_no_existe_es_404(llamar: Llamar, errores_de_esquema: Errores) -> None:
    assert es_problema(llamar("GET", RUTA), errores_de_esquema, 404, "no-encontrada")


def test_eliminar(llamar: Llamar, errores_de_esquema: Errores) -> None:
    definir(llamar, CREAR)

    assert es_problema(llamar("DELETE", RUTA), errores_de_esquema, 428, "falta-if-match")
    assert es_problema(
        llamar("DELETE", RUTA, cabeceras={"If-Match": '"2"'}),
        errores_de_esquema,
        412,
        "version-distinta",
    )
    assert llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'}).status == 204
    assert llamar("GET", RUTA).status == 404


def test_otro_usuario_no_ve_ni_toca_los_presupuestos(llamar: Llamar) -> None:
    definir(llamar, CREAR)

    assert llamar("GET", "/v1/presupuestos", usuario=OTRO_USUARIO).cuerpo == {"presupuestos": []}
    assert definir(llamar, {"If-Match": '"1"'}, usuario=OTRO_USUARIO).status == 404
    assert llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'}, usuario=OTRO_USUARIO).status == 404


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [("GET", "/v1/presupuestos"), ("GET", RUTA), ("PUT", RUTA), ("DELETE", RUTA)],
)
@pytest.mark.parametrize(
    "opciones",
    [{"usuario": None}, {"claims": claims_de_acceso(USUARIO) | {"token_use": "id"}}],
)
def test_sin_identidad_valida_es_401(
    llamar: Llamar, errores_de_esquema: Errores, metodo: str, ruta: str, opciones: dict[str, Any]
) -> None:
    respuesta = llamar(
        metodo, ruta, cuerpo={"limiteMensualCentimos": 1}, cabeceras={"If-Match": '"1"'}, **opciones
    )

    assert es_problema(respuesta, errores_de_esquema, 401, "no-autenticado")


def test_al_agotar_el_cupo_responde_429_sin_crear_nada(
    llamar: Llamar, errores_de_esquema: Errores, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CUPO_ESCRITURAS_DIA", "1")
    assert definir(llamar, CREAR).status == 201

    agotado = definir(llamar, CREAR, ruta="/v1/presupuestos/ROPA")

    assert es_problema(agotado, errores_de_esquema, 429, "cupo-agotado")
    assert "retry-after" in agotado.cabeceras
    assert len(llamar("GET", "/v1/presupuestos").cuerpo["presupuestos"]) == 1


# --- Privacidad de los logs ----------------------------------------------------------------


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(api.logger.registered_formatter)
    api.logger.addHandler(manejador)
    yield salida
    logging.getLogger(api.logger.name).removeHandler(manejador)


def test_los_logs_no_llevan_importes_ni_tokens(
    llamar: Llamar, tabla_datos: Table, logs: io.StringIO, capsys: pytest.CaptureFixture[str]
) -> None:
    definir(llamar, CREAR, limite=987654)
    definir(llamar, {"If-Match": '"1"'}, limite=-987654)  # 400
    tabla_datos.update_item(
        Key={"PK": f"USER#{USUARIO}", "SK": "BUDGET#OCIO"},
        UpdateExpression="SET categoria = :c",
        ExpressionAttributeValues={":c": "CAPRICHOS"},
    )
    llamar("GET", RUTA)  # 500, con la traza en el log

    salida = capsys.readouterr()
    todo = logs.getvalue() + salida.out + salida.err
    assert "Error no previsto" in todo  # el log existe: el test no pasa por estar vacío
    assert "987654" not in todo
    assert TOKEN not in todo
