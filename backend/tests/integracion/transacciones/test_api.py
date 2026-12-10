"""Tests del handler `finanzas-transacciones-api` con eventos HTTP API reales y moto.

Cada respuesta se valida además contra contratos/api/openapi.yaml: el handler cumple el
contrato, no solo "devuelve algo razonable".
"""

import io
import json
import logging
import time
from collections.abc import Callable, Iterator
from decimal import Decimal
from typing import Any

import pytest
from mypy_boto3_dynamodb.service_resource import Table

from contextos.transacciones.entrada import api
from contextos.transacciones.entrada.dependencias import (
    PREFIJO_IDEMPOTENCIA,
    SEGUNDOS_IDEMPOTENCIA,
)
from tests.integracion.eventos_http import (
    TOKEN,
    USUARIO,
    Respuesta,
    claims_de_acceso,
)

Llamar = Callable[..., Respuesta]
Errores = Callable[[str, Any], list[str]]

ID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"
OTRO_ID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
CLAVE = "11111111-2222-4333-8444-555555555555"
OTRA_CLAVE = "66666666-7777-4888-9999-aaaaaaaaaaaa"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
RUTA = f"/v1/transacciones/2026-12-03/{ID}"


def gasto(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": ID,
        "fecha": "2026-12-03",
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["#Viaje Lisboa"],
        "nota": "Cena",
    }
    return base | cambios


def sin_id(cuerpo: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in cuerpo.items() if k != "id"}


def registrar(llamar: Llamar, clave: str = CLAVE, **cambios: Any) -> Respuesta:
    return llamar(
        "POST", "/v1/transacciones", cuerpo=gasto(**cambios), cabeceras={"Idempotency-Key": clave}
    )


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


# --- POST: registrar ----------------------------------------------------------------------


def test_registrar(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = registrar(llamar)

    assert respuesta.status == 201
    assert errores_de_esquema("Transaccion", respuesta.cuerpo) == []
    assert respuesta.cabeceras["etag"] == '"1"'
    assert respuesta.cabeceras["location"] == RUTA
    assert respuesta.cuerpo["etiquetas"] == ["viaje-lisboa"]
    assert respuesta.cuerpo["origen"] == "MANUAL"
    assert respuesta.cuerpo["origenId"] is None
    assert respuesta.cuerpo["version"] == 1


def test_registrar_desde_una_plantilla(llamar: Llamar, errores_de_esquema: Errores) -> None:
    # ADR 0005: el cliente compone la transacción con los datos de la plantilla.
    respuesta = registrar(llamar, origen="PLANTILLA", origenId=PLANTILLA)

    assert respuesta.status == 201
    assert errores_de_esquema("Transaccion", respuesta.cuerpo) == []
    assert (respuesta.cuerpo["origen"], respuesta.cuerpo["origenId"]) == ("PLANTILLA", PLANTILLA)
    assert llamar("GET", RUTA).cuerpo == respuesta.cuerpo


def test_confirmar_un_ticket(llamar: Llamar, errores_de_esquema: Errores) -> None:
    # ADR 0024: el cliente compone la transacción con los datos revisados, con el id del ticket.
    respuesta = registrar(llamar, origen="TICKET", origenId=ID)

    assert respuesta.status == 201
    assert errores_de_esquema("Transaccion", respuesta.cuerpo) == []
    assert (respuesta.cuerpo["origen"], respuesta.cuerpo["origenId"]) == ("TICKET", ID)


def test_confirmar_un_ticket_dos_veces_da_409(llamar: Llamar, errores_de_esquema: Errores) -> None:
    # Desde dos dispositivos (dos claves distintas): el mismo id no se puede crear dos veces.
    registrar(llamar, origen="TICKET", origenId=ID)

    respuesta = registrar(llamar, clave=OTRA_CLAVE, origen="TICKET", origenId=ID, nota="Otra")

    assert es_problema(respuesta, errores_de_esquema, 409, "conflicto")


def test_confirmar_un_ticket_otra_vez_con_otra_fecha_da_409(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    # Revisión de arquitectura de la etapa 8, B1: la fecha corregida en el otro dispositivo
    # no puede dar una segunda transacción con el mismo id (la guarda TXID#).
    registrar(llamar, origen="TICKET", origenId=ID)

    otra_fecha = registrar(
        llamar, clave=OTRA_CLAVE, origen="TICKET", origenId=ID, fecha="2026-12-01"
    )

    assert es_problema(otra_fecha, errores_de_esquema, 409, "conflicto")
    assert llamar("GET", f"/v1/transacciones/2026-12-01/{ID}").status == 404


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"origen": "RECURRENTE", "origenId": "abc"}, "origen"),  # solo el sistema
        ({"origen": "IMPORTACION", "origenId": "abc"}, "origen"),
        ({"origen": "TICKET", "origenId": PLANTILLA}, "origenId"),  # no es el id (ADR 0024)
        ({"origen": "TICKET"}, "origenId"),
        ({"origen": "TICKET", "origenId": "t-1"}, "origenId"),
        ({"origen": "plantilla", "origenId": PLANTILLA}, "origen"),
        ({"origen": 1}, "origen"),
        ({"origen": "PLANTILLA"}, "origenId"),
        ({"origen": "PLANTILLA", "origenId": "tpl-1"}, "origenId"),
        ({"origen": "PLANTILLA", "origenId": None}, "origenId"),
        ({"origen": "MANUAL", "origenId": PLANTILLA}, "origenId"),
        ({"origenId": PLANTILLA}, "origenId"),
    ],
)
def test_origenes_que_la_api_no_admite(
    llamar: Llamar, errores_de_esquema: Errores, cambios: dict[str, Any], campo: str
) -> None:
    respuesta = registrar(llamar, **cambios)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == [campo]


def test_repetir_con_la_misma_clave_devuelve_lo_mismo_y_no_duplica(llamar: Llamar) -> None:
    primera = registrar(llamar)
    segunda = registrar(llamar)

    assert segunda.status == 201
    assert segunda.cuerpo == primera.cuerpo
    assert segunda.cabeceras["etag"] == primera.cabeceras["etag"]
    listado = llamar("GET", "/v1/transacciones", query={"mes": "2026-12"})
    assert len(listado.cuerpo["transacciones"]) == 1


def test_misma_clave_con_otro_cuerpo_es_422(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)

    respuesta = registrar(llamar, importeCentimos=9999)

    assert es_problema(respuesta, errores_de_esquema, 422, "clave-de-idempotencia-reutilizada")


def test_la_misma_clave_en_otro_usuario_no_choca(llamar: Llamar) -> None:
    registrar(llamar)

    respuesta = llamar(
        "POST",
        "/v1/transacciones",
        cuerpo=gasto(),
        cabeceras={"Idempotency-Key": CLAVE},
        usuario=OTRO_USUARIO,
    )

    assert respuesta.status == 201


def test_el_mismo_id_con_otra_clave_es_409(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)

    # Otro contenido: si fuera idéntico y en el mismo segundo, sería indistinguible de un
    # reintento de boto3 y no daría 409 (ADR 0009).
    respuesta = registrar(llamar, clave=OTRA_CLAVE, nota="Otra")

    assert es_problema(respuesta, errores_de_esquema, 409, "conflicto")


def test_un_error_no_se_guarda_y_se_puede_corregir_con_la_misma_clave(llamar: Llamar) -> None:
    assert registrar(llamar, importeCentimos=0).status == 400

    assert registrar(llamar).status == 201


def registros_de_idempotencia(tabla: Table) -> list[dict[str, Any]]:
    """Los registros de Powertools, sin el ítem del cupo diario (`cupo#...`, ADR 0019).

    Comprueba además que en la tabla solo hay claves con los dos prefijos que permite la
    política IAM del rol (`LeadingKeys`): el de idempotencia del contexto y `cupo#`.
    """
    items = tabla.scan()["Items"]
    claves = [str(item["id"]) for item in items]
    assert all(c.startswith((f"{PREFIJO_IDEMPOTENCIA}#", "cupo#")) for c in claves), claves
    return [item for item in items if not str(item["id"]).startswith("cupo#")]


def test_las_respuestas_se_guardan_24_horas(llamar: Llamar, tabla_idempotencia: Table) -> None:
    registrar(llamar)

    [registro] = registros_de_idempotencia(tabla_idempotencia)
    caduca = registro["expiration"]
    assert isinstance(caduca, Decimal)
    assert abs(int(caduca) - (int(time.time()) + SEGUNDOS_IDEMPOTENCIA)) < 60


def test_las_claves_de_idempotencia_llevan_el_prefijo_del_contexto(
    llamar: Llamar, tabla_idempotencia: Table
) -> None:
    # La política IAM solo deja a esta Lambda usar las claves con este prefijo (LeadingKeys):
    # si cambia, la Lambda no podría escribir sus registros.
    registrar(llamar)

    [registro] = registros_de_idempotencia(tabla_idempotencia)
    clave = registro["id"]
    assert isinstance(clave, str)
    assert clave.startswith(f"{PREFIJO_IDEMPOTENCIA}#")


# --- Identidad (etapa 3, ADR 0011) ---------------------------------------------------------
# Sin token, o con uno inválido, responde el authorizer de API Gateway y la Lambda no se
# invoca. Estos casos son los que sí llegan a la Lambda: defensa en profundidad.


@pytest.mark.parametrize(
    ("caso", "opciones"),
    [
        ("sin authorizer", {"usuario": None}),
        # La cabecera temporal de la etapa 2 ya no da identidad, aunque traiga un UUID válido.
        (
            "solo la cabecera de prueba",
            {"usuario": None, "cabeceras": {"x-usuario-prueba": USUARIO}},
        ),
        ("ID token", {"claims": claims_de_acceso(USUARIO) | {"token_use": "id"}}),
        ("sub sin forma de UUID", {"claims": claims_de_acceso("no-es-un-uuid")}),
    ],
)
@pytest.mark.parametrize(
    ("metodo", "ruta", "extra"),
    [
        ("GET", "/v1/transacciones", {"query": {"mes": "2026-12"}}),
        ("POST", "/v1/transacciones", {"cuerpo": gasto()}),
        ("GET", RUTA, {}),
        ("PUT", RUTA, {"cuerpo": sin_id(gasto()), "cabeceras": {"If-Match": '"1"'}}),
        ("DELETE", RUTA, {"cabeceras": {"If-Match": '"1"'}}),
    ],
)
def test_sin_identidad_valida_es_401_en_todas_las_rutas(
    llamar: Llamar,
    errores_de_esquema: Errores,
    caso: str,
    opciones: dict[str, Any],
    metodo: str,
    ruta: str,
    extra: dict[str, Any],
) -> None:
    # Sin mutar los diccionarios del parametrize: pytest los comparte entre combinaciones.
    cabeceras = {"Idempotency-Key": CLAVE, **extra.get("cabeceras", {})}
    cabeceras |= opciones.get("cabeceras", {})
    resto = {k: v for k, v in (extra | opciones).items() if k != "cabeceras"}

    respuesta = llamar(metodo, ruta, cabeceras=cabeceras, **resto)

    assert es_problema(respuesta, errores_de_esquema, 401, "no-autenticado")


def test_la_cabecera_de_prueba_no_suplanta_al_usuario_del_token(llamar: Llamar) -> None:
    # Con un token válido de USUARIO y la cabecera vieja con OTRO_USUARIO, manda el token.
    creada = llamar(
        "POST",
        "/v1/transacciones",
        cuerpo=gasto(),
        cabeceras={"Idempotency-Key": CLAVE, "x-usuario-prueba": OTRO_USUARIO},
    )
    assert creada.status == 201

    assert llamar("GET", RUTA).status == 200
    assert llamar("GET", RUTA, usuario=OTRO_USUARIO).status == 404


@pytest.mark.parametrize("clave", [None, "no-es-uuid"])
def test_sin_clave_de_idempotencia_valida_es_400(
    llamar: Llamar, errores_de_esquema: Errores, clave: str | None
) -> None:
    cabeceras = {} if clave is None else {"Idempotency-Key": clave}
    respuesta = llamar("POST", "/v1/transacciones", cuerpo=gasto(), cabeceras=cabeceras)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["Idempotency-Key"]


def test_errores_del_dominio_con_los_nombres_de_la_api(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    respuesta = registrar(
        llamar, importeCentimos=0, categoria="NOMINA", metodoPago="CHEQUE", etiquetas=["a", "b_c"]
    )

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["importeCentimos", "categoria", "metodoPago", "etiquetas[1]"]


def test_campos_que_faltan_o_sobran(llamar: Llamar, errores_de_esquema: Errores) -> None:
    cuerpo = {k: v for k, v in gasto().items() if k not in ("fecha", "tipo")} | {"usuarioId": "X"}
    respuesta = llamar(
        "POST", "/v1/transacciones", cuerpo=cuerpo, cabeceras={"Idempotency-Key": CLAVE}
    )

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["fecha", "tipo", "usuarioId"]


def test_un_cuerpo_en_base64(llamar: Llamar) -> None:
    respuesta = llamar(
        "POST",
        "/v1/transacciones",
        cuerpo=gasto(),
        cabeceras={"Idempotency-Key": CLAVE},
        en_base64=True,
    )

    assert respuesta.status == 201


def test_una_nota_de_mas_de_500_tras_quitar_espacios(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    assert registrar(llamar, nota=f"  {'x' * 500}  ").status == 201
    respuesta = registrar(llamar, clave=OTRA_CLAVE, id=OTRO_ID, nota="x" * 501)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["nota"]


def test_un_cuerpo_de_mas_de_16_kb(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = registrar(llamar, nota="x" * 17_000)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["cuerpo"]


def test_los_errores_de_un_cuerpo_abusivo_estan_acotados(
    llamar: Llamar, errores_de_esquema: Errores
) -> None:
    # Cientos de campos desconocidos con nombres largos: como mucho 20 errores y nombres
    # recortados, para que la respuesta no crezca con la petición (seguridad, R3).
    cuerpo = gasto() | {f"{'z' * 30}{n:03d}": 1 for n in range(300)}
    respuesta = llamar(
        "POST", "/v1/transacciones", cuerpo=cuerpo, cabeceras={"Idempotency-Key": CLAVE}
    )

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert len(respuesta.cuerpo["errores"]) == 20
    assert all(len(campo) <= 64 for campo in campos(respuesta))


@pytest.mark.parametrize("crudo", ["", "no es json", "[1, 2]", '"texto"', "{"])
def test_un_cuerpo_que_no_es_un_objeto_json(
    llamar: Llamar, errores_de_esquema: Errores, crudo: str
) -> None:
    respuesta = llamar(
        "POST", "/v1/transacciones", cuerpo_crudo=crudo, cabeceras={"Idempotency-Key": CLAVE}
    )

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["cuerpo"]


# --- GET: listar y obtener ----------------------------------------------------------------


def test_listar_el_mes(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)
    registrar(llamar, clave=OTRA_CLAVE, id=OTRO_ID, fecha="2026-12-20", metodoPago="EFECTIVO")

    respuesta = llamar("GET", "/v1/transacciones", query={"mes": "2026-12"})

    assert respuesta.status == 200
    assert errores_de_esquema("ListaDeTransacciones", respuesta.cuerpo) == []
    assert respuesta.cuerpo["mes"] == "2026-12"
    assert [t["id"] for t in respuesta.cuerpo["transacciones"]] == [OTRO_ID, ID]
    assert respuesta.cuerpo["truncado"] is False


def test_listar_con_filtros(llamar: Llamar) -> None:
    registrar(llamar)
    registrar(llamar, clave=OTRA_CLAVE, id=OTRO_ID, metodoPago="EFECTIVO", etiquetas=[])

    por_etiqueta = llamar(
        "GET", "/v1/transacciones", query={"mes": "2026-12", "etiqueta": "#Viaje Lisboa"}
    )
    por_metodo = llamar(
        "GET", "/v1/transacciones", query={"mes": "2026-12", "metodoPago": "EFECTIVO"}
    )

    assert [t["id"] for t in por_etiqueta.cuerpo["transacciones"]] == [ID]
    assert [t["id"] for t in por_metodo.cuerpo["transacciones"]] == [OTRO_ID]


@pytest.mark.parametrize(
    ("query", "campo"),
    [
        ({}, "mes"),
        ({"mes": "2026-13"}, "mes"),
        ({"mes": "2026-12", "metodoPago": "CHEQUE"}, "metodoPago"),
        ({"mes": "2026-12", "etiqueta": "mal_formada"}, "etiqueta"),
    ],
)
def test_listar_con_parametros_invalidos(
    llamar: Llamar, errores_de_esquema: Errores, query: dict[str, str], campo: str
) -> None:
    respuesta = llamar("GET", "/v1/transacciones", query=query)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == [campo]


def test_obtener_con_etag(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)

    respuesta = llamar("GET", RUTA)

    assert respuesta.status == 200
    assert errores_de_esquema("Transaccion", respuesta.cuerpo) == []
    assert respuesta.cabeceras["etag"] == '"1"'


@pytest.mark.parametrize(
    ("ruta", "usuario"),
    [
        (f"/v1/transacciones/2026-12-04/{ID}", None),
        (RUTA, OTRO_USUARIO),  # la de otra persona: como si no existiera
    ],
)
def test_obtener_lo_que_no_existe(
    llamar: Llamar, errores_de_esquema: Errores, ruta: str, usuario: str | None
) -> None:
    registrar(llamar)
    opciones = {} if usuario is None else {"usuario": usuario}

    respuesta = llamar("GET", ruta, **opciones)

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")


@pytest.mark.parametrize(
    ("ruta", "campo"),
    [
        (f"/v1/transacciones/2026-02-30/{ID}", "fecha"),
        (f"/v1/transacciones/03-12-2026/{ID}", "fecha"),
        ("/v1/transacciones/2026-12-03/con_guion_bajo", "id"),
    ],
)
def test_obtener_con_una_ruta_invalida(
    llamar: Llamar, errores_de_esquema: Errores, ruta: str, campo: str
) -> None:
    respuesta = llamar("GET", ruta)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == [campo]


def test_una_ruta_que_no_existe(llamar: Llamar, errores_de_esquema: Errores) -> None:
    respuesta = llamar("GET", "/v1/otra-cosa")

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")


# --- PUT: editar ---------------------------------------------------------------------------


def editar(llamar: Llamar, if_match: str | None, ruta: str = RUTA, **cambios: Any) -> Respuesta:
    cabeceras = {} if if_match is None else {"If-Match": if_match}
    return llamar("PUT", ruta, cuerpo=sin_id(gasto(**cambios)), cabeceras=cabeceras)


def test_editar_con_el_etag_actual(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)

    respuesta = editar(llamar, '"1"', metodoPago="BIZUM")

    assert respuesta.status == 200
    assert errores_de_esquema("Transaccion", respuesta.cuerpo) == []
    assert respuesta.cabeceras["etag"] == '"2"'
    assert "location" not in respuesta.cabeceras
    assert respuesta.cuerpo["metodoPago"] == "BIZUM"


def test_editar_con_un_etag_viejo_es_412(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)
    editar(llamar, '"1"', nota="primera")

    respuesta = editar(llamar, '"1"', nota="segunda")

    assert es_problema(respuesta, errores_de_esquema, 412, "version-distinta")
    assert llamar("GET", RUTA).cuerpo["nota"] == "primera"


def test_editar_sin_if_match_es_428(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)

    assert es_problema(editar(llamar, None), errores_de_esquema, 428, "falta-if-match")


@pytest.mark.parametrize("if_match", ["*", 'W/"1"', "1", '"1", "2"'])
def test_editar_con_un_if_match_mal_formado_es_400(
    llamar: Llamar, errores_de_esquema: Errores, if_match: str
) -> None:
    registrar(llamar)

    respuesta = editar(llamar, if_match)

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["If-Match"]


def test_editar_lo_que_no_existe_es_404(llamar: Llamar, errores_de_esquema: Errores) -> None:
    assert es_problema(editar(llamar, '"1"'), errores_de_esquema, 404, "no-encontrada")


def test_el_cuerpo_del_put_no_admite_id(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)

    respuesta = llamar("PUT", RUTA, cuerpo=gasto(), cabeceras={"If-Match": '"1"'})

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == ["id"]


@pytest.mark.parametrize("campo", ["origen", "origenId"])
def test_el_put_no_cambia_el_origen(
    llamar: Llamar, errores_de_esquema: Errores, campo: str
) -> None:
    registrar(llamar)
    cuerpo = sin_id(gasto()) | {campo: PLANTILLA if campo == "origenId" else "PLANTILLA"}

    respuesta = llamar("PUT", RUTA, cuerpo=cuerpo, cabeceras={"If-Match": '"1"'})

    assert es_problema(respuesta, errores_de_esquema, 400, "validacion")
    assert campos(respuesta) == [campo]


def test_cambiar_la_fecha_mueve_sin_duplicar(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)

    respuesta = editar(llamar, '"1"', fecha="2026-11-28")

    assert respuesta.status == 200
    assert respuesta.cabeceras["location"] == f"/v1/transacciones/2026-11-28/{ID}"
    assert respuesta.cabeceras["etag"] == '"2"'
    assert es_problema(llamar("GET", RUTA), errores_de_esquema, 404, "no-encontrada")
    assert llamar("GET", respuesta.cabeceras["location"]).status == 200
    diciembre = llamar("GET", "/v1/transacciones", query={"mes": "2026-12"})
    noviembre = llamar("GET", "/v1/transacciones", query={"mes": "2026-11"})
    assert diciembre.cuerpo["transacciones"] == []
    assert [t["id"] for t in noviembre.cuerpo["transacciones"]] == [ID]


# --- DELETE: eliminar -----------------------------------------------------------------------


def test_eliminar(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)

    respuesta = llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'})

    assert respuesta.status == 204
    assert respuesta.cuerpo is None
    assert es_problema(llamar("GET", RUTA), errores_de_esquema, 404, "no-encontrada")


def test_eliminar_con_un_etag_viejo_es_412(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)
    editar(llamar, '"1"', nota="editada")

    respuesta = llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'})

    assert es_problema(respuesta, errores_de_esquema, 412, "version-distinta")


def test_eliminar_sin_if_match_es_428(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)

    respuesta = llamar("DELETE", RUTA)

    assert es_problema(respuesta, errores_de_esquema, 428, "falta-if-match")


def test_eliminar_dos_veces_es_404(llamar: Llamar, errores_de_esquema: Errores) -> None:
    registrar(llamar)
    llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'})

    respuesta = llamar("DELETE", RUTA, cabeceras={"If-Match": '"1"'})

    assert es_problema(respuesta, errores_de_esquema, 404, "no-encontrada")


# --- 500 ---------------------------------------------------------------------------------------


def test_un_item_corrupto_es_500_sin_datos(
    llamar: Llamar, errores_de_esquema: Errores, tabla_datos: Table
) -> None:
    registrar(llamar, nota="muy secreta")
    clave = {"PK": "USER#0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a", "SK": f"TX#2026-12-03#{ID}"}
    tabla_datos.update_item(
        Key=clave,
        UpdateExpression="SET categoria = :c",
        ExpressionAttributeValues={":c": "CAPRICHOS"},
    )

    respuesta = llamar("GET", RUTA)

    assert es_problema(respuesta, errores_de_esquema, 500, "error-interno")
    assert "secreta" not in str(respuesta.cuerpo)
    assert "1250" not in str(respuesta.cuerpo)


# --- Privacidad de los logs (docs/producto.md) -----------------------------------------------


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    """Lo que escribe el Logger de Powertools, con su mismo formato JSON.

    capsys no sirve: el Logger se creó al importar el handler y escribe en el stdout de
    entonces, no en el que sustituye pytest.
    """
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(api.logger.registered_formatter)
    api.logger.addHandler(manejador)
    yield salida
    # El Logger de Powertools envuelve logging.getLogger(<servicio>) y no tiene removeHandler.
    logging.getLogger(api.logger.name).removeHandler(manejador)


def test_los_logs_no_llevan_importes_notas_ni_tokens(
    llamar: Llamar, tabla_datos: Table, logs: io.StringIO, capsys: pytest.CaptureFixture[str]
) -> None:
    registrar(llamar, importeCentimos=987654, nota="nota muy privada")
    editar(llamar, '"1"', importeCentimos=987654, nota="nota muy privada")
    registrar(llamar, importeCentimos=0)  # 400
    tabla_datos.update_item(
        Key={"PK": "USER#0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a", "SK": f"TX#2026-12-03#{ID}"},
        UpdateExpression="SET categoria = :c",
        ExpressionAttributeValues={":c": "CAPRICHOS"},
    )
    llamar("GET", RUTA)  # 500, con la traza en el log

    salida = capsys.readouterr()  # las métricas (EMF) sí van por print a stdout
    todo = logs.getvalue() + salida.out + salida.err
    assert "Error no previsto" in todo  # el log existe: el test no pasa por estar vacío
    assert "987654" not in todo
    assert "nota muy privada" not in todo
    # Cada petición lleva el token en Authorization: si el Logger registrara el evento
    # (log_event=True), aparecería aquí (privacidad, docs/producto.md; seguridad, R9).
    assert TOKEN not in todo


@pytest.mark.parametrize(
    ("opciones", "motivo"),
    [
        ({"usuario": None}, "sin-claims"),
        ({"claims": claims_de_acceso(USUARIO) | {"token_use": "id"}}, "token-use"),
        ({"claims": claims_de_acceso("SUB-RARO")}, "sub"),
    ],
)
def test_un_rechazo_de_identidad_deja_un_aviso_sin_datos_del_token(
    llamar: Llamar, logs: io.StringIO, opciones: dict[str, Any], motivo: str
) -> None:
    # Para ver en los logs por qué la Lambda da 401 (p. ej. si el frontend manda el ID token),
    # con el motivo y sin el valor de ningún claim (CLAUDE.md 3.6, docs/producto.md).
    respuesta = llamar("GET", "/v1/transacciones", query={"mes": "2026-12"}, **opciones)
    assert respuesta.status == 401

    avisos = [
        json.loads(linea)
        for linea in logs.getvalue().splitlines()
        if "Identidad rechazada" in linea
    ]
    assert len(avisos) == 1
    assert (avisos[0]["level"], avisos[0]["motivo"]) == ("WARNING", motivo)
    todo = logs.getvalue()
    assert USUARIO not in todo and "SUB-RARO" not in todo and TOKEN not in todo


def test_el_arranque_en_frio_registra_las_versiones_de_las_bibliotecas(
    llamar: Llamar, logs: io.StringIO
) -> None:
    # Para comparar el boto3 del runtime y la capa con los de desarrollo (ADR 0010).
    llamar("GET", "/v1/transacciones", query={"mes": "2026-12"})
    llamar("GET", "/v1/transacciones", query={"mes": "2026-12"})

    arranques = [
        json.loads(linea) for linea in logs.getvalue().splitlines() if "Arranque en frío" in linea
    ]
    assert len(arranques) == 1  # solo en el primero
    assert {"boto3", "botocore", "powertools"} <= arranques[0].keys()


# --- correlationId en el ítem (ADR 0015) -------------------------------------------------


def _correlation_id_guardado(tabla: Table) -> object:
    items = tabla.scan()["Items"]
    assert len(items) == 1
    return items[0].get("correlationId")


def test_cada_escritura_guarda_el_correlation_id_de_su_peticion(
    llamar: Llamar, tabla_datos: Table
) -> None:
    """El publicador lleva a los eventos el correlationId del ítem. Cada petición de prueba lleva
    un requestId (UUID) nuevo: el alta y la edición deben guardar el suyo, distinto."""
    assert registrar(llamar).status == 201
    al_crear = _correlation_id_guardado(tabla_datos)

    assert editar(llamar, '"1"', importeCentimos=999).status == 200
    al_editar = _correlation_id_guardado(tabla_datos)

    assert isinstance(al_crear, str) and len(al_crear) == 36
    assert isinstance(al_editar, str) and len(al_editar) == 36
    assert al_crear != al_editar


def test_mover_de_fecha_guarda_el_correlation_id(llamar: Llamar, tabla_datos: Table) -> None:
    assert registrar(llamar).status == 201
    al_crear = _correlation_id_guardado(tabla_datos)

    assert editar(llamar, '"1"', fecha="2026-11-30").status == 200
    al_mover = _correlation_id_guardado(tabla_datos)

    assert isinstance(al_mover, str) and al_mover != al_crear


def test_el_correlation_id_no_sale_en_la_api(llamar: Llamar) -> None:
    registrar(llamar)

    assert "correlationId" not in llamar("GET", RUTA).cuerpo


# --- Cupo diario por persona (ADR 0019) ----------------------------------------------------


def test_al_agotar_el_cupo_de_escrituras_responde_429_y_las_lecturas_siguen(
    llamar: Llamar, errores_de_esquema: Errores, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CUPO_ESCRITURAS_DIA", "1")
    assert registrar(llamar).status == 201

    agotado = registrar(llamar, clave=OTRA_CLAVE, id=OTRO_ID)

    assert es_problema(agotado, errores_de_esquema, 429, "cupo-agotado")
    assert 1 <= int(agotado.cabeceras["retry-after"]) <= 86_400
    assert llamar("GET", "/v1/transacciones", query={"mes": "2026-12"}).status == 200
    otro = llamar(
        "POST",
        "/v1/transacciones",
        cuerpo=gasto(id=OTRO_ID),
        cabeceras={"Idempotency-Key": OTRA_CLAVE},
        usuario=OTRO_USUARIO,
    )
    assert otro.status == 201
