"""Esquema de lo que devuelve la IA al comentar el mes (`contratos/ia/redaccion-resumen.v1.json`,
ADR 0026).

Se comprueba que es JSON Schema válido, que la copia del adaptador es idéntica al contrato y
que solo usa las palabras clave que Bedrock entiende en el esquema de una herramienta.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from contextos.resumen_ia.infraestructura.esquema_de_redaccion import ESQUEMA

RUTA = Path(__file__).resolve().parents[3] / "contratos" / "ia" / "redaccion-resumen.v1.json"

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
CLAVES_PROPIEDAD = {"type", "description"}


@pytest.fixture(scope="module")
def esquema() -> dict[str, Any]:
    datos: dict[str, Any] = json.loads(RUTA.read_text(encoding="utf-8"))
    return datos


def test_es_un_json_schema_valido(esquema: dict[str, Any]) -> None:
    Draft202012Validator.check_schema(esquema)


def test_la_copia_del_adaptador_es_identica(esquema: dict[str, Any]) -> None:
    assert esquema == ESQUEMA


def test_solo_palabras_clave_que_entiende_bedrock(esquema: dict[str, Any]) -> None:
    assert set(esquema) <= CLAVES_RAIZ
    for nombre, propiedad in esquema["properties"].items():
        assert set(propiedad) <= CLAVES_PROPIEDAD, nombre


@pytest.mark.parametrize(
    ("respuesta", "valida"),
    [
        ({"comentario": "Buen mes: has ahorrado más que en octubre."}, True),
        ({}, False),
        ({"comentario": 3}, False),
        ({"comentario": "Hola", "extra": True}, False),
    ],
)
def test_que_respuestas_cumplen(esquema: dict[str, Any], respuesta: Any, valida: bool) -> None:
    errores = list(Draft202012Validator(esquema).iter_errors(respuesta))
    assert (errores == []) is valida
