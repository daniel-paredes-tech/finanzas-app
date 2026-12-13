"""Tests del handler `finanzas-recurrentes-api` con eventos HTTP API y moto.

Cada respuesta se valida además contra contratos/api/openapi.yaml.
"""

import io
import logging
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from contextos.recurrentes.entrada import api
from contextos.recurrentes.entrada.dependencias import PREFIJO_IDEMPOTENCIA
from tests.integracion.eventos_http import TOKEN, USUARIO, Respuesta, claims_de_acceso
from tests.unit.recurrentes.fabricas import id_numero

Llamar = Callable[..., Respuesta]
Errores = Callable[[str, Any], list[str]]

ID = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
OTRO_ID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
CLAVE = "5f0c6b1e-2d3a-4b5c-8d9e-0f1a2b3c4d5e"
OTRA_CLAVE = "6a1d7c2f-3e4b-4c6d-9e0f-1a2b3c4d5e6f"
RUTA = f"/v1/recurrentes/{ID}"


def alquiler(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "nombre": "Alquiler",
        "tipo": "GASTO",
        "importeCentimos": 80000,
        "categoria": "VIVIENDA",
        "metodoPago": "TRANSFERENCIA",
        "naturalezaGasto": "FIJO",
        "diaDelMes": 1,
        "activo": True,
    }
    return base | cambios


def crear(llamar: Llamar, clave: str = CLAVE, **cambios: Any) -> Respuesta:
    cuerpo = alquiler(**cambios)
    cuerpo.setdefault("id", ID)
    return llamar("POST", "/v1/recurrentes", cuerpo=cuerpo, cabeceras={"Idempotency-Key": clave})


def editar(llamar: Llamar, if_match: str | None, **cambios: Any) -> Respuesta:
    cabeceras = {} if if_match is None else {"If-Match": if_match}
    return llamar("PUT", RUTA, cuerpo=alquiler(**cambios), cabeceras=cabeceras)


def es_problema(respuesta: Respuesta, errores_de_esquema: Errores, status: int, tipo: str) -> bool:
    assert respuesta.cabeceras["content-type"] == "application/problem+json"
    assert errores_de_esquema("Problema", respuesta.cuerpo) == []
    return bool(
        respuesta.status == status
        and respuesta.cuerpo["status"] == status
        and respuesta.cuerpo["type"] == f"urn:finanzas:problema:{tipo}"
    )


def test_crear(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = crear(llamar)

    assert respuesta.status == 201
    assert errores_de_esquema("Recurrente", respuesta.cuerpo) == []
    assert (respuesta.cuerpo["ultimoMesGenerado"], respuesta.cuerpo["version"]) == (None, 1)
    assert respuesta.cabeceras["etag"] == '"1"'
    assert respuesta.cabeceras["location"] == RUTA


def test_repetir_con_la_misma_clave_devuelve_lo_mismo(llamar: Llamar) -> None:
    primera = crear(llamar)
    repetida = crear(llamar)

    assert (repetida.status, repetida.cuerpo) == (201, primera.cuerpo)
    assert len(llamar("GET", "/v1/recurrentes").cuerpo["recurrentes"]) == 1


def test_misma_clave_con_otro_cuerpo_es_422(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    otra = crear(llamar, importeCentimos=1)

    assert es_problema(otra, errores_de_esquema, 422, "clave-de-idempotencia-reutilizada")


def test_el_mismo_id_con_otra_clave_es_409(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    assert es_problema(
        crear(llamar, OTRA_CLAVE, nombre="Otro"), errores_de_esquema, 409, "conflicto"
    )


def test_el_numero_31_es_409_de_limite(llamar: Llamar, errores_de_esquema: Errores) -> None:
    for n in range(30):
        assert crear(llamar, id_numero(n + 100), id=id_numero(n)).status == 201

    respuesta = crear(llamar, OTRA_CLAVE)

    assert es_problema(respuesta, errores_de_esquema, 409, "limite-alcanzado")


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"diaDelMes": 32}, "diaDelMes"),
        ({"importeCentimos": 0}, "importeCentimos"),
        ({"naturalezaGasto": None}, "naturalezaGasto"),
        ({"categoria": "NOMINA"}, "categoria"),
        ({"activo": "si"}, "activo"),
        ({"etiquetas": ["#"]}, "etiquetas[0]"),
    ],
)
def test_validacion_con_los_nombres_de_la_api(
    llamar: Llamar, errores_de_esquema: Errores, cambios: dict[str, Any], campo: str
) -> None:
    respuesta = crear(llamar, **cambios)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert [e["campo"] for e in respuesta.cuerpo["errores"]] == [campo]


def test_crear_normaliza_las_etiquetas(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = crear(llamar, etiquetas=["#Casa", "casa", " Luz "])

    assert respuesta.status == 201
    assert errores_de_esquema("Recurrente", respuesta.cuerpo) == []
    assert respuesta.cuerpo["etiquetas"] == ["casa", "luz"]


def test_listar_por_dia(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar, diaDelMes=20, nombre="Luz")
    crear(llamar, OTRA_CLAVE, id=OTRO_ID, diaDelMes=1, nombre="Alquiler")

    listado = llamar("GET", "/v1/recurrentes")

    assert errores_de_esquema("ListaDeRecurrentes", listado.cuerpo) == []
    assert [r["nombre"] for r in listado.cuerpo["recurrentes"]] == ["Alquiler", "Luz"]


def test_obtener_editar_y_eliminar(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    assert llamar("GET", RUTA).cabeceras["etag"] == '"1"'
    editado = editar(llamar, '"1"', diaDelMes=31, activo=False)
    assert (editado.status, editado.cabeceras["etag"]) == (200, '"2"')
    assert errores_de_esquema("Recurrente", editado.cuerpo) == []
    assert (editado.cuerpo["diaDelMes"], editado.cuerpo["activo"]) == (31, False)
    assert es_problema(editar(llamar, '"1"'), errores_de_esquema, 412, "version-distinta")
    assert es_problema(editar(llamar, None), errores_de_esquema, 428, "falta-if-match")
    assert llamar("DELETE", RUTA, cabeceras={"If-Match": '"2"'}).status == 204
    assert es_problema(llamar("GET", RUTA), errores_de_esquema, 404, "no-encontrada")


def test_otro_usuario_no_ve_ni_toca_los_recurrentes(llamar: Llamar) -> None:
    crear(llamar)

    assert llamar("GET", "/v1/recurrentes", usuario=OTRO_USUARIO).cuerpo == {"recurrentes": []}
    assert llamar("GET", RUTA, usuario=OTRO_USUARIO).status == 404
    assert llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'}, usuario=OTRO_USUARIO).status == 404


def test_un_id_de_ruta_invalido(llamar: Llamar, errores_de_esquema: Errores) -> None:
    assert es_problema(
        llamar("GET", "/v1/recurrentes/rec-1"), errores_de_esquema, 400, "validacion"
    )


def test_la_idempotencia_usa_el_prefijo_del_contexto(
    llamar: Llamar, tabla_idempotencia: Table
) -> None:
    crear(llamar)

    claves = [str(i["id"]) for i in tabla_idempotencia.scan()["Items"]]

    assert all(c.startswith((f"{PREFIJO_IDEMPOTENCIA}#", "cupo#")) for c in claves), claves
    assert any(c.startswith(f"{PREFIJO_IDEMPOTENCIA}#") for c in claves)


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [
        ("GET", "/v1/recurrentes"),
        ("POST", "/v1/recurrentes"),
        ("GET", RUTA),
        ("PUT", RUTA),
        ("DELETE", RUTA),
    ],
)
@pytest.mark.parametrize(
    "opciones",
    [{"usuario": None}, {"claims": claims_de_acceso(USUARIO) | {"token_use": "id"}}],
)
def test_sin_identidad_valida_es_401(
    llamar: Llamar, errores_de_esquema: Errores, metodo: str, ruta: str, opciones: dict[str, Any]
) -> None:
    respuesta = llamar(
        metodo,
        ruta,
        cuerpo=alquiler(id=ID),
        cabeceras={"Idempotency-Key": CLAVE, "If-Match": '"1"'},
        **opciones,
    )

    assert es_problema(respuesta, errores_de_esquema, 401, "no-autenticado")


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(api.logger.registered_formatter)
    api.logger.addHandler(manejador)
    yield salida
    logging.getLogger(api.logger.name).removeHandler(manejador)


def test_los_logs_no_llevan_nombres_importes_ni_tokens(
    llamar: Llamar, tabla_datos: Table, logs: io.StringIO, capsys: pytest.CaptureFixture[str]
) -> None:
    crear(llamar, nombre="Nombre muy privado", importeCentimos=987654)
    editar(llamar, '"1"', nombre="Nombre muy privado", importeCentimos=0)  # 400
    tabla_datos.update_item(
        Key={"PK": f"USER#{USUARIO}", "SK": f"REC#{ID}"},
        UpdateExpression="SET categoria = :c",
        ExpressionAttributeValues={":c": "CAPRICHOS"},
    )
    llamar("GET", RUTA)  # 500

    salida = capsys.readouterr()
    todo = logs.getvalue() + salida.out + salida.err
    assert "Error no previsto" in todo
    assert "987654" not in todo
    assert "Nombre muy privado" not in todo
    assert TOKEN not in todo
