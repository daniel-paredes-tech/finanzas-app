"""Handler de `finanzas-contador-usos-plantillas` (ADR 0018) con eventos reales y moto."""

import os
from collections.abc import Iterator
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

os.environ["POWERTOOLS_TRACE_DISABLED"] = "true"
os.environ["POWERTOOLS_METRICS_NAMESPACE"] = "finanzas-test"

from contextos.plantillas.entrada import contador_usos  # noqa: E402
from contextos.plantillas.entrada.eventos_de_uso import EventoNoValido  # noqa: E402
from contextos.plantillas.infraestructura.repositorio_usos_dynamodb import (  # noqa: E402
    RepositorioDeUsosDynamoDB,
)
from tests.integracion.plantillas.conftest import ContextoFalso  # noqa: E402

TABLA = "finanzas-datos-test"
USUARIO = "a1b2c3d4-0000-7000-8000-000000000001"
PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"


def evento(tipo: str, tx: str, version: int = 1, origen: str = "PLANTILLA") -> dict[str, Any]:
    transaccion: dict[str, Any] = {
        "id": tx,
        "fecha": "2026-12-03",
        "version": version,
        "tipo": "GASTO",
        "importeCentimos": 150,
        "moneda": "EUR",
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": [],
        "origen": origen,
    }
    if origen != "MANUAL":
        transaccion["origenId"] = PLANTILLA
    return {
        "id": f"eb-{tx}-{tipo}",
        "source": "finanzas.transacciones",
        "detail-type": tipo,
        "detail": {
            "version": 1,
            "idEvento": f"e-{tx}",
            "ocurridoEn": "2026-12-03T10:00:00Z",
            "correlationId": "c-1",
            "usuarioId": USUARIO,
            "transaccion": transaccion,
        },
    }


@pytest.fixture
def invocar(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    contador_usos._caso_de_uso.cache_clear()
    yield lambda e: contador_usos.handler(
        e, ContextoFalso(function_name="finanzas-contador-usos-plantillas")
    )
    contador_usos._caso_de_uso.cache_clear()


def usos(cliente: DynamoDBClient) -> int | None:
    conteo = RepositorioDeUsosDynamoDB(cliente, TABLA).obtener_conteo(USUARIO, PLANTILLA)
    return None if conteo is None else conteo.usos


def test_registrar_y_borrar_cuenta_y_descuenta(
    invocar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    invocar(evento("TransaccionRegistrada", "tx-1"))
    invocar(evento("TransaccionRegistrada", "tx-2"))
    invocar(evento("TransaccionRegistrada", "tx-2"))  # repetido
    assert usos(cliente_dynamodb) == 2

    invocar(evento("TransaccionEliminada", "tx-1"))
    assert usos(cliente_dynamodb) == 1


def test_una_transaccion_manual_no_toca_nada(
    invocar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    invocar(evento("TransaccionRegistrada", "tx-1", origen="MANUAL"))

    assert usos(cliente_dynamodb) is None
    assert cliente_dynamodb.scan(TableName=TABLA)["Count"] == 0


def test_un_evento_no_valido_sale_como_excepcion_para_ir_a_reintentos(invocar: Any) -> None:
    malo = evento("TransaccionRegistrada", "tx-1")
    malo["source"] = "otro"

    with pytest.raises(EventoNoValido):
        invocar(malo)
