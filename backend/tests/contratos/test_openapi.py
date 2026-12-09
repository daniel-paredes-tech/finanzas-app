"""Tests del contrato de la API (`contratos/api/openapi.yaml`).

No basta con que el YAML sea un OpenAPI válido: se comprueba con ejemplos que los esquemas
aceptan y rechazan lo que deben, y que las rutas cumplen las reglas de CLAUDE.md 3.4 y 3.5.
"""

from collections.abc import Callable
from typing import Any

import pytest
from openapi_spec_validator import validate

# La firma del fixture errores_de_esquema (tests/conftest.py). No se importa del conftest: pytest lo
# carga por su cuenta, y con --import-mode=importlib importarlo otra vez lo duplicaría.
Errores = Callable[[str, Any], list[str]]

ID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"
ID_PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
METODOS = ("get", "post", "put", "delete")


def gasto(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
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


def ingreso(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "fecha": "2026-12-01",
        "tipo": "INGRESO",
        "importeCentimos": 180000,
        "categoria": "NOMINA",
        "metodoPago": "TRANSFERENCIA",
    }
    return base | cambios


def transaccion_respuesta(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = gasto(id=ID, etiquetas=["viaje-lisboa"]) | {
        "origen": "MANUAL",
        "origenId": None,
        "version": 1,
        "creadoEn": "2026-12-03T10:00:00Z",
        "actualizadoEn": "2026-12-03T10:00:00Z",
    }
    return base | cambios


def plantilla(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "nombre": "Café",
        "tipo": "GASTO",
        "importeCentimos": 150,
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["#Desayuno"],
        "orden": 0,
    }
    return base | cambios


def plantilla_respuesta(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = plantilla(id=ID_PLANTILLA, etiquetas=["desayuno"]) | {
        "version": 1,
        "creadoEn": "2026-12-06T10:00:00Z",
        "actualizadoEn": "2026-12-06T10:00:00Z",
    }
    return base | cambios


def operaciones(openapi: dict[str, Any]) -> list[tuple[str, str, dict[str, Any]]]:
    return [
        (ruta, metodo, operacion)
        for ruta, item in openapi["paths"].items()
        for metodo, operacion in item.items()
        if metodo in METODOS
    ]


def nombres_de_parametros(openapi: dict[str, Any], operacion: dict[str, Any]) -> set[str]:
    nombres = set()
    for parametro in operacion.get("parameters", []):
        if "$ref" in parametro:
            parametro = openapi["components"]["parameters"][parametro["$ref"].split("/")[-1]]
        if parametro.get("required"):
            nombres.add(parametro["name"])
    return nombres


# --- El documento -------------------------------------------------------------------


def test_es_un_openapi_3_1_valido(openapi: dict[str, Any]) -> None:
    assert openapi["openapi"].startswith("3.1")
    validate(openapi)


def test_todas_las_rutas_estan_versionadas(openapi: dict[str, Any]) -> None:
    assert all(ruta.startswith("/v1/") for ruta in openapi["paths"])


def test_cada_operacion_tiene_id_unico_y_documenta_el_error_interno(
    openapi: dict[str, Any],
) -> None:
    ids = [operacion["operationId"] for _, _, operacion in operaciones(openapi)]

    assert len(ids) == len(set(ids))
    for _, _, operacion in operaciones(openapi):
        assert "500" in operacion["responses"]


def test_todas_las_operaciones_documentan_el_401(openapi: dict[str, Any]) -> None:
    for ruta, metodo, operacion in operaciones(openapi):
        assert "401" in operacion["responses"], (ruta, metodo)


# --- Autenticación (etapa 3, ADR 0011) ----------------------------------------------------


def test_la_identidad_es_un_token_jwt_bearer(openapi: dict[str, Any]) -> None:
    esquemas = openapi["components"]["securitySchemes"]

    assert set(esquemas) == {"bearerAuth"}
    bearer = esquemas["bearerAuth"]
    assert (bearer["type"], bearer["scheme"], bearer["bearerFormat"]) == ("http", "bearer", "JWT")
    assert openapi["security"] == [{"bearerAuth": []}]


def test_ninguna_operacion_se_salta_la_autenticacion(openapi: dict[str, Any]) -> None:
    # `security: []` en una operación la haría pública; otro esquema, distinta del resto.
    for ruta, metodo, operacion in operaciones(openapi):
        assert operacion.get("security", openapi["security"]) == openapi["security"], (
            ruta,
            metodo,
        )


def test_la_cabecera_de_prueba_ya_no_existe(openapi: dict[str, Any]) -> None:
    # El contrato entero, no solo los esquemas de seguridad: tampoco como parámetro.
    assert "x-usuario-prueba" not in repr(openapi).lower()
    assert "usuarioprueba" not in repr(openapi).lower()


def test_el_401_documenta_los_dos_formatos(openapi: dict[str, Any]) -> None:
    # Sin token o con uno inválido responde el authorizer de API Gateway ({"message": ...});
    # con un token válido que no es de acceso, la Lambda (problem+json).
    contenido = openapi["components"]["responses"]["NoAutenticado"]["content"]

    assert contenido["application/json"]["schema"] == {
        "$ref": "#/components/schemas/MensajeDeApiGateway"
    }
    assert contenido["application/problem+json"]["schema"] == {
        "$ref": "#/components/schemas/Problema"
    }


def test_los_post_exigen_idempotency_key(openapi: dict[str, Any]) -> None:
    for ruta, metodo, operacion in operaciones(openapi):
        if metodo == "post":
            assert "Idempotency-Key" in nombres_de_parametros(openapi, operacion), ruta
            assert "422" in operacion["responses"], ruta


# PUT que también crean (ADR 0022): If-Match **o** If-None-Match: *, así que ninguna de las dos
# es obligatoria por sí sola. Que falten las dos sigue siendo un 428.
PUT_QUE_CREAN = {"/v1/presupuestos/{categoria}"}


def test_put_y_delete_exigen_if_match_y_documentan_412_y_428(openapi: dict[str, Any]) -> None:
    for ruta, metodo, operacion in operaciones(openapi):
        if metodo in ("put", "delete"):
            assert {"412", "428"} <= set(operacion["responses"]), ruta
            if metodo == "put" and ruta in PUT_QUE_CREAN:
                continue
            assert "If-Match" in nombres_de_parametros(openapi, operacion), ruta


def test_los_put_que_crean_documentan_if_match_e_if_none_match(openapi: dict[str, Any]) -> None:
    for ruta in PUT_QUE_CREAN:
        operacion = openapi["paths"][ruta]["put"]
        parametros = {
            openapi["components"]["parameters"][p["$ref"].split("/")[-1]]["name"]
            for p in operacion["parameters"]
        }
        assert {"If-Match", "If-None-Match"} <= parametros, ruta
        assert {"200", "201", "404"} <= set(operacion["responses"]), ruta


def test_los_errores_de_la_lambda_son_problem_json(openapi: dict[str, Any]) -> None:
    for nombre, respuesta in openapi["components"]["responses"].items():
        if nombre != "DemasiadasPeticiones":  # el 429 lo genera API Gateway
            assert "application/problem+json" in respuesta["content"], nombre


# --- Cuerpos de entrada ---------------------------------------------------------------


def test_acepta_un_gasto_y_un_ingreso_validos(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("TransaccionNueva", gasto(id=ID)) == []
    assert errores_de_esquema("TransaccionNueva", ingreso(id=ID)) == []
    assert errores_de_esquema("DatosTransaccion", gasto()) == []
    assert errores_de_esquema("DatosTransaccion", ingreso(naturalezaGasto=None, nota=None)) == []


@pytest.mark.parametrize(
    ("caso", "cuerpo"),
    [
        ("sin id", gasto()),
        ("id que no es UUID v4", gasto(id="123")),
        ("id en mayúsculas", gasto(id=ID.upper())),
        ("importe cero", gasto(id=ID, importeCentimos=0)),
        ("importe con decimales", gasto(id=ID, importeCentimos=12.5)),
        ("importe de más de un millón", gasto(id=ID, importeCentimos=100_000_001)),
        ("tipo desconocido", gasto(id=ID, tipo="TRASPASO")),
        ("gasto sin naturaleza", gasto(id=ID, naturalezaGasto=None)),
        ("gasto con categoría de ingreso", gasto(id=ID, categoria="NOMINA")),
        ("ingreso con categoría de gasto", ingreso(id=ID, categoria="OCIO")),
        ("ingreso con naturaleza", ingreso(id=ID, naturalezaGasto="FIJO")),
        ("método de pago desconocido", gasto(id=ID, metodoPago="DOMICILIACION")),
        ("más de 10 etiquetas", gasto(id=ID, etiquetas=[f"e{n}" for n in range(11)])),
        ("etiqueta vacía", gasto(id=ID, etiquetas=[""])),
        ("fecha con hora", gasto(id=ID, fecha="2026-12-03T10:00:00Z")),
        ("campo desconocido", gasto(id=ID, usuarioId="otro")),
        ("origen elegido por el cliente", gasto(id=ID, origen="RECURRENTE")),
        ("version elegida por el cliente", gasto(id=ID, version=7)),
    ],
)
def test_rechaza_una_transaccion_nueva_invalida(
    errores_de_esquema: Errores, caso: str, cuerpo: dict[str, Any]
) -> None:
    assert errores_de_esquema("TransaccionNueva", cuerpo), caso


def test_la_nota_de_entrada_se_mide_sin_los_espacios_de_los_lados(
    errores_de_esquema: Errores,
) -> None:
    # El dominio cuenta los 500 caracteres tras quitar espacios: el contrato no debe
    # rechazar antes lo que la API acepta. La nota larga la rechaza la API (test_api.py).
    assert errores_de_esquema("TransaccionNueva", gasto(id=ID, nota=f"  {'x' * 500}  ")) == []


def test_el_put_no_admite_id_en_el_cuerpo(errores_de_esquema: Errores) -> None:
    # El id va en la ruta y no cambia nunca, ni siquiera al mover la transacción (ADR 0002).
    assert errores_de_esquema("DatosTransaccion", gasto(id=ID))


# --- Respuestas ---------------------------------------------------------------------


def test_acepta_una_transaccion_de_respuesta_valida(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("Transaccion", transaccion_respuesta()) == []
    respuesta_ingreso = transaccion_respuesta(
        **ingreso(), naturalezaGasto=None, etiquetas=[], nota=None
    )
    assert errores_de_esquema("Transaccion", respuesta_ingreso) == []


def test_una_transaccion_de_otro_origen_puede_tener_un_id_determinista(
    errores_de_esquema: Errores,
) -> None:
    # ADR 0005: p. ej. los recurrentes. El POST sigue exigiendo UUID v4 (TransaccionNueva).
    recurrente = transaccion_respuesta(id="REC-abc-2026-12", origen="RECURRENTE", origenId="abc")

    assert errores_de_esquema("Transaccion", recurrente) == []
    assert errores_de_esquema("TransaccionNueva", gasto(id="REC-abc-2026-12"))


@pytest.mark.parametrize(
    ("caso", "cuerpo"),
    [
        ("id con almohadilla", transaccion_respuesta(id="REC#abc")),
        ("etiqueta que acaba en guion", transaccion_respuesta(etiquetas=["viaje-"])),
        ("etiqueta que es solo un guion", transaccion_respuesta(etiquetas=["-"])),
        ("etiqueta sin normalizar", transaccion_respuesta(etiquetas=["#Viaje Lisboa"])),
        ("etiquetas repetidas", transaccion_respuesta(etiquetas=["a", "a"])),
        ("sin version", {k: v for k, v in transaccion_respuesta().items() if k != "version"}),
        ("instante sin Z", transaccion_respuesta(creadoEn="2026-12-03T10:00:00+01:00")),
        ("con un atributo de DynamoDB", transaccion_respuesta(PK="USER#x")),
    ],
)
def test_rechaza_una_transaccion_de_respuesta_invalida(
    errores_de_esquema: Errores, caso: str, cuerpo: dict[str, Any]
) -> None:
    assert errores_de_esquema("Transaccion", cuerpo), caso


def test_problema_de_validacion(errores_de_esquema: Errores) -> None:
    problema = {
        "type": "urn:finanzas:problema:validacion",
        "title": "La petición no es válida",
        "status": 400,
        "errores": [{"campo": "importeCentimos", "mensaje": "Debe ser mayor que 0."}],
    }

    assert errores_de_esquema("Problema", problema) == []
    assert errores_de_esquema("Problema", problema | {"type": "about:blank"})


@pytest.mark.parametrize(
    ("etag", "valido"),
    [
        ('"1"', True),
        ('"4294967295"', True),
        ("1", False),
        ('W/"1"', False),
        ("*", False),
        ('"0"', False),
        ('"12345678901"', False),  # más de 10 cifras, como compartido/etag.py
    ],
)
def test_formato_del_etag(errores_de_esquema: Errores, etag: str, valido: bool) -> None:
    assert (errores_de_esquema("ETag", etag) == []) is valido


# --- Origen de las transacciones (ADR 0005) -----------------------------------------------


def test_acepta_una_transaccion_registrada_desde_una_plantilla(errores_de_esquema: Errores) -> None:
    desde_plantilla = gasto(id=ID, origen="PLANTILLA", origenId=ID_PLANTILLA)

    assert errores_de_esquema("TransaccionNueva", desde_plantilla) == []
    assert errores_de_esquema("TransaccionNueva", gasto(id=ID, origen="MANUAL")) == []


def test_acepta_una_transaccion_confirmada_desde_un_ticket(errores_de_esquema: Errores) -> None:
    # ADR 0024: el id de la transacción es el del ticket. Que coincidan lo comprueba la API.
    desde_ticket = gasto(id=ID, origen="TICKET", origenId=ID)

    assert errores_de_esquema("TransaccionNueva", desde_ticket) == []


@pytest.mark.parametrize(
    ("caso", "cuerpo"),
    [
        ("plantilla sin origenId", gasto(id=ID, origen="PLANTILLA")),
        ("ticket sin origenId", gasto(id=ID, origen="TICKET")),
        ("manual con origenId", gasto(id=ID, origen="MANUAL", origenId=ID_PLANTILLA)),
        ("origenId sin origen", gasto(id=ID, origenId=ID_PLANTILLA)),
        ("origenId que no es UUID v4", gasto(id=ID, origen="PLANTILLA", origenId="tpl-1")),
        ("ticket con origenId que no es UUID v4", gasto(id=ID, origen="TICKET", origenId="t-1")),
        ("origen del sistema", gasto(id=ID, origen="IMPORTACION", origenId=ID_PLANTILLA)),
        ("recurrente", gasto(id=ID, origen="RECURRENTE", origenId=ID_PLANTILLA)),
    ],
)
def test_rechaza_un_origen_invalido_al_registrar(
    errores_de_esquema: Errores, caso: str, cuerpo: dict[str, Any]
) -> None:
    assert errores_de_esquema("TransaccionNueva", cuerpo), caso


def test_el_put_no_cambia_el_origen(errores_de_esquema: Errores) -> None:
    # origen y origenId no se editan (ADR 0005): el PUT no los admite.
    assert errores_de_esquema("DatosTransaccion", gasto(origen="PLANTILLA"))
    assert errores_de_esquema("DatosTransaccion", gasto(origenId=ID_PLANTILLA))


def test_la_respuesta_lleva_origen_id_solo_si_no_es_manual(errores_de_esquema: Errores) -> None:
    desde_plantilla = transaccion_respuesta(origen="PLANTILLA", origenId=ID_PLANTILLA)

    assert errores_de_esquema("Transaccion", desde_plantilla) == []
    assert errores_de_esquema("Transaccion", transaccion_respuesta(origenId=ID_PLANTILLA))
    assert errores_de_esquema("Transaccion", transaccion_respuesta(origen="PLANTILLA"))
    sin_origen_id = {k: v for k, v in transaccion_respuesta().items() if k != "origenId"}
    assert errores_de_esquema("Transaccion", sin_origen_id)


# --- Tope del listado ---------------------------------------------------------------------


def test_el_listado_dice_si_esta_truncado(errores_de_esquema: Errores) -> None:
    lista = {"mes": "2026-12", "transacciones": [transaccion_respuesta()], "truncado": False}

    assert errores_de_esquema("ListaDeTransacciones", lista) == []
    assert errores_de_esquema("ListaDeTransacciones", lista | {"truncado": None})
    sin_truncado = {k: v for k, v in lista.items() if k != "truncado"}
    assert errores_de_esquema("ListaDeTransacciones", sin_truncado)


def test_el_listado_tiene_como_mucho_500_transacciones(errores_de_esquema: Errores) -> None:
    def lista(n: int) -> dict[str, Any]:
        return {"mes": "2026-12", "transacciones": [transaccion_respuesta()] * n, "truncado": True}

    assert errores_de_esquema("ListaDeTransacciones", lista(500)) == []
    assert errores_de_esquema("ListaDeTransacciones", lista(501))


# --- Plantillas -------------------------------------------------------------------------------


def test_acepta_plantillas_validas(errores_de_esquema: Errores) -> None:
    sin_importe_ni_metodo = plantilla(importeCentimos=None, metodoPago=None)
    minima = {"nombre": "Nómina", "tipo": "INGRESO", "categoria": "NOMINA"}

    assert errores_de_esquema("PlantillaNueva", plantilla(id=ID_PLANTILLA)) == []
    assert errores_de_esquema("PlantillaNueva", minima | {"id": ID_PLANTILLA}) == []
    assert errores_de_esquema("DatosPlantilla", sin_importe_ni_metodo) == []
    assert errores_de_esquema("DatosPlantilla", plantilla(orden=999)) == []


@pytest.mark.parametrize(
    ("caso", "cuerpo"),
    [
        ("sin id", plantilla()),
        ("id que no es UUID v4", plantilla(id="tpl-1")),
        ("sin nombre", {k: v for k, v in plantilla(id=ID_PLANTILLA).items() if k != "nombre"}),
        ("nombre vacío", plantilla(id=ID_PLANTILLA, nombre="")),
        ("importe cero", plantilla(id=ID_PLANTILLA, importeCentimos=0)),
        ("gasto sin naturaleza", plantilla(id=ID_PLANTILLA, naturalezaGasto=None)),
        ("gasto con categoría de ingreso", plantilla(id=ID_PLANTILLA, categoria="NOMINA")),
        (
            "ingreso con naturaleza",
            plantilla(id=ID_PLANTILLA, tipo="INGRESO", categoria="NOMINA"),
        ),
        ("método desconocido", plantilla(id=ID_PLANTILLA, metodoPago="DOMICILIACION")),
        ("orden negativo", plantilla(id=ID_PLANTILLA, orden=-1)),
        ("orden de más", plantilla(id=ID_PLANTILLA, orden=1000)),
        ("más de 10 etiquetas", plantilla(id=ID_PLANTILLA, etiquetas=[f"e{n}" for n in range(11)])),
        ("campo desconocido", plantilla(id=ID_PLANTILLA, usos=3)),
        ("version elegida por el cliente", plantilla(id=ID_PLANTILLA, version=2)),
    ],
)
def test_rechaza_una_plantilla_nueva_invalida(
    errores_de_esquema: Errores, caso: str, cuerpo: dict[str, Any]
) -> None:
    assert errores_de_esquema("PlantillaNueva", cuerpo), caso


def test_el_put_de_plantilla_no_admite_id_en_el_cuerpo(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("DatosPlantilla", plantilla(id=ID_PLANTILLA))


@pytest.mark.parametrize("usos", [0, 3])
def test_el_listado_puede_traer_los_usos_de_cada_plantilla(
    errores_de_esquema: Errores, usos: int
) -> None:
    """ADR 0018: `usos` es opcional (solo en el listado) y un entero desde 0."""
    assert errores_de_esquema("Plantilla", plantilla_respuesta(usos=usos)) == []


def test_acepta_una_plantilla_de_respuesta_valida(errores_de_esquema: Errores) -> None:
    sin_importe = plantilla_respuesta(importeCentimos=None, metodoPago=None)

    assert errores_de_esquema("Plantilla", plantilla_respuesta()) == []
    assert errores_de_esquema("Plantilla", sin_importe) == []
    assert errores_de_esquema("ListaDePlantillas", {"plantillas": []}) == []


@pytest.mark.parametrize(
    ("caso", "cuerpo"),
    [
        ("etiqueta sin normalizar", plantilla_respuesta(etiquetas=["#Desayuno"])),
        ("nombre de más de 40", plantilla_respuesta(nombre="x" * 41)),
        ("sin version", {k: v for k, v in plantilla_respuesta().items() if k != "version"}),
        ("con un atributo de DynamoDB", plantilla_respuesta(SK="TEMPLATE#x")),
        ("usos negativo", plantilla_respuesta(usos=-1)),
        ("usos no entero", plantilla_respuesta(usos="3")),
    ],
)
def test_rechaza_una_plantilla_de_respuesta_invalida(
    errores_de_esquema: Errores, caso: str, cuerpo: dict[str, Any]
) -> None:
    assert errores_de_esquema("Plantilla", cuerpo), caso


def test_el_listado_de_plantillas_tiene_el_tope_de_lectura(errores_de_esquema: Errores) -> None:
    # 40 y no 30: el límite de altas es blando (ADR 0012) y el listado deja margen.
    def lista(n: int) -> dict[str, Any]:
        return {"plantillas": [plantilla_respuesta()] * n}

    assert errores_de_esquema("ListaDePlantillas", lista(40)) == []
    assert errores_de_esquema("ListaDePlantillas", lista(41))


def test_problema_de_limite_alcanzado(errores_de_esquema: Errores) -> None:
    problema = {
        "type": "urn:finanzas:problema:limite-alcanzado",
        "title": "Se ha alcanzado el límite",
        "status": 409,
    }

    assert errores_de_esquema("Problema", problema) == []


# --- Informes (ADR 0017) -------------------------------------------------------------------


def resumen_del_mes(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "mes": "2026-12",
        "ingresos": 200000,
        "gastos": 85000,
        "fijos": 83000,
        "variables": 2000,
        "porCategoria": {"NOMINA": 200000, "VIVIENDA": 80000, "OTROS_GASTOS": 5000},
        "porMetodoPago": {"TRANSFERENCIA": 80000, "TARJETA": 5000},
        "tasaAhorroPuntosBasicos": 5750,
        "numTransacciones": 4,
        "recalculadoEn": "2026-12-03T10:00:05Z",
    }
    return base | cambios


@pytest.mark.parametrize(
    "resumen",
    [
        pytest.param(resumen_del_mes(), id="completo"),
        pytest.param(
            resumen_del_mes(
                ingresos=0,
                gastos=0,
                fijos=0,
                variables=0,
                porCategoria={},
                porMetodoPago={},
                tasaAhorroPuntosBasicos=None,
                numTransacciones=0,
                recalculadoEn=None,
            ),
            id="mes-sin-calcular",
        ),
        pytest.param(resumen_del_mes(tasaAhorroPuntosBasicos=-25000), id="tasa-negativa"),
    ],
)
def test_acepta_un_resumen_valido(errores_de_esquema: Errores, resumen: dict[str, Any]) -> None:
    assert errores_de_esquema("ResumenDelMes", resumen) == []


@pytest.mark.parametrize(
    "resumen",
    [
        pytest.param(resumen_del_mes(tasaAhorroPuntosBasicos=0.2575), id="tasa-con-decimales"),
        pytest.param(resumen_del_mes(gastos=-1), id="suma-negativa"),
        pytest.param(resumen_del_mes(ingresos=1999.5), id="importe-con-decimales"),
        pytest.param(resumen_del_mes(porCategoria={"ocio": 5}), id="codigo-en-minusculas"),
        pytest.param(resumen_del_mes(porMetodoPago={"TARJETA": 0}), id="desglose-a-cero"),
        pytest.param(resumen_del_mes(recalculadoEn="2026-12-03T10:00:05"), id="instante-sin-z"),
        pytest.param(resumen_del_mes(version=3), id="campo-interno"),
        pytest.param(
            {k: v for k, v in resumen_del_mes().items() if k != "recalculadoEn"},
            id="sin-recalculado-en",
        ),
    ],
)
def test_rechaza_un_resumen_invalido(errores_de_esquema: Errores, resumen: dict[str, Any]) -> None:
    assert errores_de_esquema("ResumenDelMes", resumen) != []


def mes_de_la_evolucion(mes: str = "2026-12", **cambios: Any) -> dict[str, Any]:
    return {"mes": mes, "ingresos": 0, "gastos": 0, "tasaAhorroPuntosBasicos": None} | cambios


def test_la_evolucion_tiene_de_1_a_24_meses(errores_de_esquema: Errores) -> None:
    meses = [mes_de_la_evolucion(f"2026-{n:02d}") for n in range(1, 13)]

    assert errores_de_esquema("Evolucion", {"meses": meses[:1]}) == []
    assert errores_de_esquema("Evolucion", {"meses": meses + meses}) == []
    assert errores_de_esquema("Evolucion", {"meses": []}) != []
    assert errores_de_esquema("Evolucion", {"meses": meses + meses + meses[:1]}) != []
    assert errores_de_esquema("Evolucion", {"meses": [mes_de_la_evolucion(gastos=1.5)]}) != []


def test_las_rutas_de_informes_exigen_su_mes(openapi: dict[str, Any]) -> None:
    rutas = openapi["paths"]
    resumen = {p["name"]: p for p in rutas["/v1/informes/resumen"]["get"]["parameters"]}
    evolucion = {p["name"]: p for p in rutas["/v1/informes/evolucion"]["get"]["parameters"]}

    assert resumen["mes"]["required"] is True
    # ADR 0017: el servidor no sabe el mes local de la persona, así que no hay valor por defecto.
    assert evolucion["hasta"]["required"] is True
    assert evolucion["meses"]["schema"] == {
        "type": "integer",
        "minimum": 1,
        "maximum": 24,
        "default": 6,
    }
