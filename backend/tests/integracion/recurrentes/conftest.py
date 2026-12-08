"""Fixtures de los handlers de recurrentes."""

import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from mypy_boto3_dynamodb.service_resource import Table

# Antes de importar los handlers: Tracer y Metrics leen su configuración al crearse.
os.environ["POWERTOOLS_TRACE_DISABLED"] = "true"
os.environ["POWERTOOLS_METRICS_NAMESPACE"] = "finanzas-test"

from contextos.recurrentes.entrada import api, ejecutor  # noqa: E402
from tests.integracion.eventos_http import Respuesta, evento  # noqa: E402

Llamar = Callable[..., Respuesta]
Ejecutar = Callable[[Any], dict[str, Any]]


@dataclass
class ContextoFalso:
    """Lo mínimo de LambdaContext que usan Logger e idempotencia."""

    function_name: str = "finanzas-recurrentes"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-recurrentes"
    )
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000


@pytest.fixture
def llamar(
    tabla_datos: Table, tabla_idempotencia: Table, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Llamar]:
    """Invoca el handler real de la API (tablas en moto) y devuelve la respuesta leída."""
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("TABLA_IDEMPOTENCIA", tabla_idempotencia.name)
    api._app.cache_clear()

    def invocar(metodo: str, ruta: str, **opciones: Any) -> Respuesta:
        return Respuesta.de(api.handler(evento(metodo, ruta, **opciones), ContextoFalso()))

    yield invocar
    api._app.cache_clear()


@pytest.fixture
def ejecutar(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> Iterator[Ejecutar]:
    """Invoca el handler real del ejecutor con el evento que se le pase."""
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    ejecutor._caso_de_uso.cache_clear()
    numero = iter(range(1, 100))

    def invocar(evento_ejecutor: Any) -> dict[str, Any]:
        contexto = ContextoFalso(aws_request_id=f"invocacion-{next(numero)}")
        respuesta: dict[str, Any] = ejecutor.handler(evento_ejecutor, contexto)
        return respuesta

    yield invocar
    ejecutor._caso_de_uso.cache_clear()
