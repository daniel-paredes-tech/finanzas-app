"""Fixtures del handler de la API de transacciones."""

import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from mypy_boto3_dynamodb.service_resource import Table

# Antes de importar el handler: Tracer y Metrics leen su configuración al crearse.
os.environ["POWERTOOLS_TRACE_DISABLED"] = "true"
os.environ["POWERTOOLS_SERVICE_NAME"] = "transacciones"
os.environ["POWERTOOLS_METRICS_NAMESPACE"] = "finanzas-test"

from contextos.transacciones.entrada import api  # noqa: E402
from tests.integracion.transacciones.eventos_http import Respuesta, evento  # noqa: E402

Llamar = Callable[..., Respuesta]


@dataclass
class ContextoFalso:
    """Lo mínimo de LambdaContext que usan Logger e idempotencia."""

    function_name: str = "finanzas-transacciones-api"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-transacciones-api"
    )
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000


@pytest.fixture
def llamar(
    tabla_datos: Table, tabla_idempotencia: Table, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Llamar]:
    """Invoca el handler real (con las dos tablas en moto) y devuelve la respuesta leída."""
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("TABLA_IDEMPOTENCIA", tabla_idempotencia.name)
    api._app.cache_clear()  # cada test construye sus dependencias contra su moto

    def invocar(metodo: str, ruta: str, **opciones: Any) -> Respuesta:
        return Respuesta.de(api.handler(evento(metodo, ruta, **opciones), ContextoFalso()))

    yield invocar
    api._app.cache_clear()
