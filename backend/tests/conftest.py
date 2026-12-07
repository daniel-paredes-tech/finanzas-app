"""Configuración común de pytest.

- unit/: dominio y casos de uso con puertos falsos (sin AWS ni mocks de AWS).
- integracion/: adaptadores y handlers contra moto.
- contratos/: eventos y API contra sus esquemas (contratos/).

Los fixtures de los contratos están aquí, y no en contratos/, porque también los usan otros
tests: los del handler (integracion/) validan sus respuestas contra el contrato de la API, y los
de los traductores y consumidores validan los eventos contra sus esquemas.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

RUTA_CONTRATOS = Path(__file__).resolve().parents[2] / "contratos"
RUTA_OPENAPI = RUTA_CONTRATOS / "api" / "openapi.yaml"
RUTA_EVENTOS = RUTA_CONTRATOS / "eventos"
# URI con la que se registra el documento para resolver sus `$ref` internos.
_URI = "urn:finanzas:openapi"

Errores = Callable[[str, Any], list[str]]


@pytest.fixture(scope="session")
def openapi() -> dict[str, Any]:
    with RUTA_OPENAPI.open(encoding="utf-8") as archivo:
        documento: dict[str, Any] = yaml.safe_load(archivo)
    return documento


@pytest.fixture(scope="session")
def errores_de_esquema(openapi: dict[str, Any]) -> Errores:
    """Devuelve una función: (nombre del esquema, instancia) → lista de errores (vacía si vale).

    OpenAPI 3.1 usa JSON Schema 2020-12, así que se valida con jsonschema tal cual.
    """
    registro: Registry[Any] = Registry().with_resource(
        _URI, Resource.from_contents(openapi, default_specification=DRAFT202012)
    )

    def errores(nombre: str, instancia: Any) -> list[str]:
        esquema = {"$ref": f"{_URI}#/components/schemas/{nombre}"}
        validador = Draft202012Validator(esquema, registry=registro)
        return [error.message for error in validador.iter_errors(instancia)]

    return errores


@pytest.fixture(scope="session")
def esquemas_de_eventos() -> dict[str, dict[str, Any]]:
    """Los esquemas de contratos/eventos/, por nombre de archivo sin `.json`.

    Ejemplo de nombre: `TransaccionRegistrada.v1`.
    """
    return {
        ruta.name.removesuffix(".json"): json.loads(ruta.read_text(encoding="utf-8"))
        for ruta in sorted(RUTA_EVENTOS.glob("*.json"))
    }


@pytest.fixture(scope="session")
def errores_de_evento(esquemas_de_eventos: dict[str, dict[str, Any]]) -> Errores:
    """Devuelve una función: (nombre del esquema, evento) → lista de errores (vacía si vale).

    Los esquemas se enlazan entre sí por su `$id` (`urn:finanzas:eventos:comun:v1`), así que se
    registran todos. Con FORMAT_CHECKER, `format: date` rechaza también fechas imposibles.
    """
    registro: Registry[Any] = Registry().with_resources(
        (esquema["$id"], Resource.from_contents(esquema, default_specification=DRAFT202012))
        for esquema in esquemas_de_eventos.values()
    )

    def errores(nombre: str, evento: Any) -> list[str]:
        validador = Draft202012Validator(
            esquemas_de_eventos[nombre],
            registry=registro,
            format_checker=Draft202012Validator.FORMAT_CHECKER,
        )
        return [error.message for error in validador.iter_errors(evento)]

    return errores
