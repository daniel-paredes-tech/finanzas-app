"""Tests del handler `finanzas-plantillas-api` con eventos HTTP API reales y moto.

Cada respuesta se valida además contra contratos/api/openapi.yaml.
"""

import io
import logging
import time
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from contextos.plantillas.aplicacion.repositorio_usos import ConteoGuardado
from contextos.plantillas.entrada import api
from contextos.plantillas.entrada.dependencias import PREFIJO_IDEMPOTENCIA, SEGUNDOS_IDEMPOTENCIA
from contextos.plantillas.infraestructura.repositorio_usos_dynamodb import (
    RepositorioDeUsosDynamoDB,
)
from tests.integracion.eventos_http import TOKEN, USUARIO, Respuesta, claims_de_acceso
from tests.unit.plantillas.aplicacion.fabricas import id_numero

Llamar = Callable[..., Respuesta]
Errores = Callable[[str, Any], list[str]]

ID = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
OTRO_ID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
CLAVE = "11111111-2222-4333-8444-555555555555"
OTRA_CLAVE = "66666666-7777-4888-9999-aaaaaaaaaaaa"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
RUTA = f"/v1/plantillas/{ID}"


def plantilla(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": ID,
        "nombre": "  Café  ",
        "tipo": "GASTO",
        "importeCentimos": 150,
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["#Desayuno"],
        "orden": 0,
    }
    return base | cambios


def sin_id(cuerpo: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in cuerpo.items() if k != "id"}


def crear(llamar: Llamar, clave: str = CLAVE, **cambios: Any) -> Respuesta:
    return llamar(
        "POST", "/v1/plantillas", cuerpo=plantilla(**cambios), cabeceras={"Idempotency-Key": clave}
    )


def registros_de_idempotencia(tabla: Table) -> list[dict[str, Any]]:
    """Los registros de Powertools, sin el ítem del cupo diario (`cupo#...`, ADR 0019).

    Comprueba además que en la tabla solo hay claves con los dos prefijos que permite la
    política IAM del rol (`LeadingKeys`): el de idempotencia del contexto y `cupo#`.
    """
    items = tabla.scan()["Items"]
    claves = [str(item["id"]) for item in items]
    assert all(c.startswith((f"{PREFIJO_IDEMPOTENCIA}#", "cupo#")) for c in claves), claves
    return [item for item in items if not str(item["id"]).startswith("cupo#")]


def editar(llamar: Llamar, if_match: str | None, **cambios: Any) -> Respuesta:
    cabeceras = {} if if_match is None else {"If-Match": if_match}
    return llamar("PUT", RUTA, cuerpo=sin_id(plantilla(**cambios)), cabeceras=cabeceras)


def eliminar(llamar: Llamar, if_match: str | None, ruta: str = RUTA) -> Respuesta:
    cabeceras = {} if if_match is None else {"If-Match": if_match}
    return llamar("DELETE", ruta, cabeceras=cabeceras)


def es_problema(respuesta: Respuesta, errores_de_esquema: Errores, status: int, tipo: str) -> bool:
    assert respuesta.cabeceras["content-type"] == "application/problem+json"
    assert errores_de_esquema("Problema", respuesta.cuerpo) == []
    return bool(
        respuesta.status == status
        and respuesta.cuerpo["status"] == status
        and respuesta.cuerpo["type"] == f"urn:finanzas:problema:{tipo}"
    )


def campos(respuesta: Respuesta) -> list[str]:
    return [e["campo"] for e in respuesta.cuerpo["errores"]]


# --- POST: crear ----------------------------------------------------------------------------


def test_crear(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = crear(llamar)

    assert respuesta.status == 201
    assert errores_de_esquema("Plantilla", respuesta.cuerpo) == []
    assert respuesta.cabeceras["etag"] == '"1"'
    assert respuesta.cabeceras["location"] == RUTA
    assert respuesta.cuerpo["nombre"] == "Café"
    assert respuesta.cuerpo["etiquetas"] == ["desayuno"]
    assert respuesta.cuerpo["version"] == 1


def test_crear_sin_importe_ni_metodo(llamar: Llamar, errores_de_esquema: Errores) -> None:
    cuerpo = {"id": ID, "nombre": "Súper", "tipo": "GASTO", "categoria": "ALIMENTACION"}
    cuerpo |= {"naturalezaGasto": "VARIABLE"}

    respuesta = llamar(
        "POST", "/v1/plantillas", cuerpo=cuerpo, cabeceras={"Idempotency-Key": CLAVE}
    )

    assert respuesta.status == 201
    assert errores_de_esquema("Plantilla", respuesta.cuerpo) == []
    assert respuesta.cuerpo["importeCentimos"] is None
    assert respuesta.cuerpo["metodoPago"] is None
    assert (respuesta.cuerpo["etiquetas"], respuesta.cuerpo["orden"]) == ([], 0)


def test_repetir_con_la_misma_clave_devuelve_lo_mismo_y_no_duplica(llamar: Llamar) -> None:
    primera = crear(llamar)
    segunda = crear(llamar)

    assert segunda.status == 201
    assert segunda.cuerpo == primera.cuerpo
    assert len(llamar("GET", "/v1/plantillas").cuerpo["plantillas"]) == 1


def test_misma_clave_con_otro_cuerpo_es_422(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    respuesta = crear(llamar, nombre="Otra")

    assert es_problema(respuesta, errores_de_esquema, 422, "clave-de-idempotencia-reutilizada")


def test_el_mismo_id_con_otra_clave_es_409(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    respuesta = crear(llamar, clave=OTRA_CLAVE, nombre="Otra")

    assert es_problema(respuesta, errores_de_esquema, 409, "conflicto")


def test_la_numero_31_es_409_de_limite_y_se_puede_reintentar_tras_borrar(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    for n in range(30):
        assert crear(llamar, clave=id_numero(100 + n), id=id_numero(n)).status == 201

    respuesta = crear(llamar)

    assert es_problema(respuesta, errores_de_esquema, 409, "limite-alcanzado")
    # El error no se guarda en la idempotencia: tras borrar una, la misma clave funciona.
    assert eliminar(llamar, '"1"', f"/v1/plantillas/{id_numero(0)}").status == 204
    assert crear(llamar).status == 201


def test_sin_clave_de_idempotencia_es_400(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = llamar("POST", "/v1/plantillas", cuerpo=plantilla())

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["Idempotency-Key"]


def test_errores_del_dominio_con_los_nombres_de_la_api(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    respuesta = crear(
        llamar, importeCentimos=0, categoria="NOMINA", metodoPago="CHEQUE", orden=-1, nombre=""
    )

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["nombre", "importeCentimos", "categoria", "metodoPago", "orden"]


def test_campos_que_faltan_o_sobran(llamar: Llamar, errores_de_esquema: Errores) -> None:
    cuerpo = {k: v for k, v in plantilla().items() if k not in ("nombre", "tipo")} | {"usos": 3}

    respuesta = llamar(
        "POST", "/v1/plantillas", cuerpo=cuerpo, cabeceras={"Idempotency-Key": CLAVE}
    )

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["nombre", "tipo", "usos"]


def test_un_id_que_no_es_uuid_v4(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = crear(llamar, id="tpl-1")

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["id"]


def test_las_respuestas_se_guardan_24_horas_con_el_prefijo_del_contexto(
    llamar: Llamar, tabla_idempotencia: Table
) -> None:
    # La política IAM solo deja a esta Lambda usar las claves con este prefijo (LeadingKeys).
    crear(llamar)

    [registro] = registros_de_idempotencia(tabla_idempotencia)
    assert str(registro["id"]).startswith(f"{PREFIJO_IDEMPOTENCIA}#")
    assert PREFIJO_IDEMPOTENCIA == "plantillas-api.crear"
    caduca = registro["expiration"]
    assert isinstance(caduca, Decimal)
    assert abs(int(caduca) - (int(time.time()) + SEGUNDOS_IDEMPOTENCIA)) < 60


# --- GET ---------------------------------------------------------------------------------


def test_listar_por_orden(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar, nombre="Bus", orden=2)
    crear(llamar, clave=OTRA_CLAVE, id=OTRO_ID, nombre="Café", orden=1)

    respuesta = llamar("GET", "/v1/plantillas")

    assert respuesta.status == 200
    assert errores_de_esquema("ListaDePlantillas", respuesta.cuerpo) == []
    assert [p["nombre"] for p in respuesta.cuerpo["plantillas"]] == ["Café", "Bus"]


def test_el_listado_trae_los_usos_y_no_cambia_el_orden(
    llamar: Llamar, cliente_dynamodb: DynamoDBClient, errores_de_esquema: Errores
) -> None:
    """ADR 0018 y decisión C1: el número se muestra, pero el orden sigue siendo `orden`."""
    crear(llamar, nombre="Bus", orden=2)
    crear(llamar, clave=OTRA_CLAVE, id=OTRO_ID, nombre="Café", orden=1)
    usos = RepositorioDeUsosDynamoDB(cliente_dynamodb, "finanzas-datos-test")
    usos.guardar_conteo(USUARIO, ID, ConteoGuardado(usos=7, version=3), None, datetime.now(UTC))

    respuesta = llamar("GET", "/v1/plantillas")

    assert errores_de_esquema("ListaDePlantillas", respuesta.cuerpo) == []
    assert [(p["nombre"], p["usos"]) for p in respuesta.cuerpo["plantillas"]] == [
        ("Café", 0),
        ("Bus", 7),
    ]


def test_obtener_una_plantilla_no_trae_usos(llamar: Llamar) -> None:
    """Solo el listado lleva `usos` (contrato): GET y PUT no dependen del contador."""
    crear(llamar)

    assert "usos" not in llamar("GET", RUTA).cuerpo


def test_listar_sin_plantillas(llamar: Llamar) -> None:
    assert llamar("GET", "/v1/plantillas").cuerpo == {"plantillas": []}


def test_obtener_con_etag(llamar: Llamar, errores_de_esquema: Errores) -> None:
    creada = crear(llamar)

    respuesta = llamar("GET", RUTA)

    assert respuesta.status == 200
    assert errores_de_esquema("Plantilla", respuesta.cuerpo) == []
    assert respuesta.cuerpo == creada.cuerpo
    assert respuesta.cabeceras["etag"] == '"1"'


def test_obtener_lo_que_no_existe(llamar: Llamar, errores_de_esquema: Errores) -> None:
    assert es_problema(llamar("GET", RUTA), errores_de_esquema, 404, "no-encontrada")


def test_un_id_de_ruta_invalido(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = llamar("GET", "/v1/plantillas/tpl-1")

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["id"]


def test_otro_usuario_no_ve_ni_toca_las_plantillas(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    crear(llamar)

    assert llamar("GET", "/v1/plantillas", usuario=OTRO_USUARIO).cuerpo == {"plantillas": []}
    assert llamar("GET", RUTA, usuario=OTRO_USUARIO).status == 404
    otro_borra = llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'}, usuario=OTRO_USUARIO)
    assert es_problema(otro_borra, errores_de_esquema, 404, "no-encontrada")
    assert llamar("GET", RUTA).status == 200


# --- PUT y DELETE ------------------------------------------------------------------------


def test_editar_con_el_etag_actual(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    respuesta = editar(llamar, '"1"', orden=5, metodoPago=None)

    assert respuesta.status == 200
    assert errores_de_esquema("Plantilla", respuesta.cuerpo) == []
    assert respuesta.cabeceras["etag"] == '"2"'
    assert (respuesta.cuerpo["orden"], respuesta.cuerpo["metodoPago"]) == (5, None)


def test_editar_con_un_etag_viejo_es_412(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)
    editar(llamar, '"1"', orden=5)

    respuesta = editar(llamar, '"1"', orden=9)

    assert es_problema(respuesta, errores_de_esquema, 412, "version-distinta")
    assert llamar("GET", RUTA).cuerpo["orden"] == 5


def test_editar_sin_if_match_es_428(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    assert es_problema(editar(llamar, None), errores_de_esquema, 428, "falta-if-match")


def test_editar_lo_que_no_existe_es_404(llamar: Llamar, errores_de_esquema: Errores) -> None:
    assert es_problema(editar(llamar, '"1"'), errores_de_esquema, 404, "no-encontrada")


def test_el_cuerpo_del_put_no_admite_id(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    respuesta = llamar("PUT", RUTA, cuerpo=plantilla(), cabeceras={"If-Match": '"1"'})

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["id"]


def test_eliminar(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    assert eliminar(llamar, '"1"').status == 204
    assert es_problema(llamar("GET", RUTA), errores_de_esquema, 404, "no-encontrada")
    # Dos veces: ya no existe.
    assert es_problema(eliminar(llamar, '"1"'), errores_de_esquema, 404, "no-encontrada")


def test_eliminar_con_un_etag_viejo_es_412(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)
    editar(llamar, '"1"', orden=5)

    assert es_problema(eliminar(llamar, '"1"'), errores_de_esquema, 412, "version-distinta")


def test_eliminar_sin_if_match_es_428(llamar: Llamar, errores_de_esquema: Errores) -> None:
    crear(llamar)

    assert es_problema(eliminar(llamar, None), errores_de_esquema, 428, "falta-if-match")


# --- Identidad (ADR 0011) ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("metodo", "ruta"),
    [
        ("GET", "/v1/plantillas"),
        ("POST", "/v1/plantillas"),
        ("GET", RUTA),
        ("PUT", RUTA),
        ("DELETE", RUTA),
    ],
)
@pytest.mark.parametrize(
    "opciones",
    [{"usuario": None}, {"claims": claims_de_acceso(USUARIO) | {"token_use": "id"}}],
)
def test_sin_identidad_valida_es_401_en_todas_las_rutas(
    llamar: Llamar, errores_de_esquema: Errores, metodo: str, ruta: str, opciones: dict[str, Any]
) -> None:
    respuesta = llamar(
        metodo,
        ruta,
        cuerpo=plantilla(),
        cabeceras={"Idempotency-Key": CLAVE, "If-Match": '"1"'},
        **opciones,
    )

    assert es_problema(respuesta, errores_de_esquema, 401, "no-autenticado")


# --- Privacidad de los logs (docs/producto.md) -----------------------------------------------


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    """Lo que escribe el Logger de Powertools (capsys no sirve: escribe en el stdout de cuando
    se importó el handler)."""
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
    editar(llamar, '"1"', nombre="Nombre muy privado", importeCentimos=987654)
    crear(llamar, clave=OTRA_CLAVE, importeCentimos=0)  # 400
    tabla_datos.update_item(
        Key={"PK": f"USER#{USUARIO}", "SK": f"TEMPLATE#{ID}"},
        UpdateExpression="SET categoria = :c",
        ExpressionAttributeValues={":c": "CAPRICHOS"},
    )
    llamar("GET", RUTA)  # 500, con la traza en el log

    salida = capsys.readouterr()
    todo = logs.getvalue() + salida.out + salida.err
    assert "Error no previsto" in todo  # el log existe: el test no pasa por estar vacío
    assert "987654" not in todo
    assert "Nombre muy privado" not in todo
    assert TOKEN not in todo


# --- Cupo diario por persona (ADR 0019) ----------------------------------------------------


def test_al_agotar_el_cupo_de_escrituras_responde_429_sin_crear_nada(
    llamar: Llamar, errores_de_esquema: Errores, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CUPO_ESCRITURAS_DIA", "1")
    assert crear(llamar).status == 201

    agotado = crear(llamar, clave=OTRA_CLAVE, id=OTRO_ID)

    assert agotado.status == 429
    assert agotado.cabeceras["content-type"] == "application/problem+json"
    assert errores_de_esquema("Problema", agotado.cuerpo) == []
    assert agotado.cuerpo["type"] == "urn:finanzas:problema:cupo-agotado"
    assert "retry-after" in agotado.cabeceras
    assert [p["id"] for p in llamar("GET", "/v1/plantillas").cuerpo["plantillas"]] == [ID]
