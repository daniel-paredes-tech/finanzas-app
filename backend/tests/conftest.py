"""Configuración común de pytest.

- unit/: dominio y casos de uso con puertos falsos (sin AWS ni mocks de AWS).
- integracion/: adaptadores y handlers contra moto.
- contratos/: eventos y API contra sus esquemas (contratos/).

Los fixtures del contrato OpenAPI están aquí, y no en contratos/, porque también los usan
los tests del handler (integracion/) para validar sus respuestas contra el contrato.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

RUTA_OPENAPI = Path(__file__).resolve().parents[2] / "contratos" / "api" / "openapi.yaml"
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
