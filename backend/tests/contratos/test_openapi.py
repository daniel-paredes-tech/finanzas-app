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
        "version": 1,
        "creadoEn": "2026-12-03T10:00:00Z",
        "actualizadoEn": "2026-12-03T10:00:00Z",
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


def test_put_y_delete_exigen_if_match_y_documentan_412_y_428(openapi: dict[str, Any]) -> None:
    for ruta, metodo, operacion in operaciones(openapi):
        if metodo in ("put", "delete"):
            assert "If-Match" in nombres_de_parametros(openapi, operacion), ruta
            assert {"412", "428"} <= set(operacion["responses"]), ruta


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
    recurrente = transaccion_respuesta(id="REC-abc-2026-12", origen="RECURRENTE")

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
