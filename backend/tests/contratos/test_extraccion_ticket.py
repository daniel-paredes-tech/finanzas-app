"""Esquema de lo que devuelve la IA al leer un ticket (`contratos/ia/extraccion-ticket.v1.json`,
ADR 0025).

Se comprueba que es JSON Schema válido, que sus listas son las de la API (si se añade una
categoría a la API y no aquí, la IA nunca la sugeriría) y que solo usa las palabras clave que
Bedrock entiende en el esquema de una herramienta.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from contextos.tickets.infraestructura.esquema_de_extraccion import ESQUEMA
from contextos.tickets.infraestructura.lectura_desde_ia import errores_de_lectura

RUTA = Path(__file__).resolve().parents[3] / "contratos" / "ia" / "extraccion-ticket.v1.json"

# Lo que puede llevar el objeto raíz y cada propiedad. Los límites finos (fecha real, importe
# máximo, longitud) los comprueba el dominio, que no depende de qué entienda cada modelo.
CLAVES_RAIZ = {
    "$schema",
    "$id",
    "title",
    "description",
    "type",
    "additionalProperties",
    "required",
    "properties",
}
CLAVES_PROPIEDAD = {"type", "description", "enum"}


@pytest.fixture(scope="module")
def esquema() -> dict[str, Any]:
    datos: dict[str, Any] = json.loads(RUTA.read_text(encoding="utf-8"))
    return datos


def errores(esquema: dict[str, Any], respuesta: Any) -> list[str]:
    return [e.message for e in Draft202012Validator(esquema).iter_errors(respuesta)]


def test_es_un_json_schema_valido(esquema: dict[str, Any]) -> None:
    Draft202012Validator.check_schema(esquema)


def test_las_categorias_son_las_de_gasto_de_la_api(
    esquema: dict[str, Any], openapi: dict[str, Any]
) -> None:
    api = openapi["components"]["schemas"]
    assert esquema["properties"]["categoria"]["enum"] == api["CategoriaGasto"]["enum"]
    assert esquema["properties"]["metodoPago"]["enum"] == api["MetodoPagoDeTicket"]["enum"]


def test_solo_usa_palabras_clave_que_entiende_bedrock(esquema: dict[str, Any]) -> None:
    assert set(esquema) <= CLAVES_RAIZ
    for nombre, propiedad in esquema["properties"].items():
        assert set(propiedad) <= CLAVES_PROPIEDAD, nombre
        assert propiedad.get("description"), f"{nombre}: el modelo necesita la descripción"


@pytest.mark.parametrize(
    "respuesta",
    [
        {
            "legible": True,
            "fechaImpresa": "05/12/2026",
            "totalImpreso": "15,79",
            "comercio": "Supermercado Ejemplo",
            "categoria": "ALIMENTACION",
            "metodoPago": "TARJETA",
        },
        {"legible": True, "totalImpreso": "15,79"},
        {"legible": False},
    ],
)
def test_acepta_respuestas_validas(esquema: dict[str, Any], respuesta: dict[str, Any]) -> None:
    assert errores(esquema, respuesta) == []


@pytest.mark.parametrize(
    ("caso", "respuesta"),
    [
        ("sin legible", {"totalImpreso": "15,79"}),
        ("importe como número", {"legible": True, "totalImpreso": 15.79}),
        ("campo de la versión anterior", {"legible": True, "fecha": "2026-12-05"}),
        ("categoría inventada", {"legible": True, "categoria": "SUPERMERCADO"}),
        ("categoría de ingreso", {"legible": True, "categoria": "NOMINA"}),
        ("método que no sale en un ticket", {"legible": True, "metodoPago": "BIZUM"}),
        ("dato de más", {"legible": True, "nif": "B00000000"}),
        ("no es un objeto", ["legible"]),
    ],
)
def test_rechaza_respuestas_invalidas(esquema: dict[str, Any], caso: str, respuesta: Any) -> None:
    assert errores(esquema, respuesta), caso


# --- El adaptador de Bedrock (ADR 0025) ----------------------------------------------------


def test_la_copia_del_adaptador_es_identica(esquema: dict[str, Any]) -> None:
    assert esquema == ESQUEMA


EJEMPLOS: list[Any] = [
    {"legible": True, "fechaImpresa": "05/12/2026", "totalImpreso": "15,79"},
    {"legible": False},
    {"legible": True, "categoria": "ALIMENTACION", "metodoPago": "EFECTIVO"},
    {"legible": True, "comercio": "Tienda"},
    {},
    {"totalImpreso": "15,79"},
    {"legible": 1},
    {"legible": "true"},
    {"legible": True, "totalImpreso": 15.79},
    {"legible": True, "categoria": "NOMINA"},
    {"legible": True, "metodoPago": "BIZUM"},
    {"legible": True, "nif": "B00000000"},
    {"legible": True, "comercio": None},
    ["legible"],
    "legible",
    None,
]


@pytest.mark.parametrize("ejemplo", EJEMPLOS)
def test_el_validador_del_adaptador_coincide_con_jsonschema(
    esquema: dict[str, Any], ejemplo: Any
) -> None:
    # El adaptador no puede usar jsonschema (ADR 0010): su validador debe decidir lo mismo.
    assert (errores_de_lectura(ejemplo, esquema) == []) == (errores(esquema, ejemplo) == [])
