"""Handler de `finanzas-solicitudes-transacciones` (ADR 0005 y 0020) con lotes de SQS y moto.

Cada mensaje de la cola es el evento de EventBridge entero (la regla no lo transforma). Un
mensaje que falla se devuelve en `batchItemFailures` (ReportBatchItemFailures): SQS solo
reintenta ese, y tras varios intentos va a la cola de fallidos.
"""

import json
import os
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

os.environ["POWERTOOLS_TRACE_DISABLED"] = "true"
os.environ["POWERTOOLS_METRICS_NAMESPACE"] = "finanzas-test"

from contextos.transacciones.dominio.origen import Origen  # noqa: E402
from contextos.transacciones.entrada import solicitudes  # noqa: E402
from contextos.transacciones.infraestructura.repositorio_dynamodb import (  # noqa: E402
    RepositorioDeTransaccionesDynamoDB,
)
from tests.integracion.transacciones.conftest import ContextoFalso  # noqa: E402

TABLA = "finanzas-datos-test"
USUARIO = "a1b2c3d4-0000-7000-8000-000000000001"
IMPORTACION = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"


def id_(n: int) -> str:
    return f"IMP-{n:064x}"


def solicitud(n: int = 1, **cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": id_(n),
        "fecha": "2026-11-28",
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "moneda": "EUR",
        "categoria": "OTROS_GASTOS",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": [],
        "origen": "IMPORTACION",
        "origenId": IMPORTACION,
        "nota": "SUPERMERCADO EJEMPLO",
    }
    return base | cambios


def evento(
    sol: dict[str, Any], source: str = "finanzas.importacion", **detail: Any
) -> dict[str, Any]:
    return {
        "id": "eb-1",
        "detail-type": "TransaccionSolicitada",
        "source": source,
        "detail": {
            "version": 1,
            "idEvento": "e-1",
            "ocurridoEn": "2026-12-07T10:00:00Z",
            "correlationId": "c-importacion",
            "usuarioId": USUARIO,
            "solicitud": sol,
        }
        | detail,
    }


def lote(*eventos: dict[str, Any] | str) -> dict[str, Any]:
    return {
        "Records": [
            {
                "messageId": f"m-{i}",
                "body": e if isinstance(e, str) else json.dumps(e),
                "eventSource": "aws:sqs",
            }
            for i, e in enumerate(eventos)
        ]
    }


@pytest.fixture
def invocar(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    pausas: list[float] = []
    monkeypatch.setattr(solicitudes, "dormir", pausas.append)
    solicitudes._caso_de_uso.cache_clear()

    def llamar(e: dict[str, Any]) -> dict[str, Any]:
        contexto = ContextoFalso(function_name="finanzas-solicitudes-transacciones")
        respuesta: dict[str, Any] = solicitudes.handler(e, contexto)
        return respuesta

    llamar.pausas = pausas  # type: ignore[attr-defined]
    yield llamar
    solicitudes._caso_de_uso.cache_clear()


def guardada(cliente: DynamoDBClient, n: int = 1) -> Any:
    return RepositorioDeTransaccionesDynamoDB(cliente, TABLA).obtener(
        USUARIO, date(2026, 11, 28), id_(n)
    )


def test_crea_las_transacciones_pedidas_con_su_concepto(
    invocar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    respuesta = invocar(lote(evento(solicitud(1)), evento(solicitud(2))))

    assert respuesta == {"batchItemFailures": []}
    creada = guardada(cliente_dynamodb, 1)
    assert creada is not None
    assert (creada.origen, creada.origen_id, creada.datos.nota) == (
        Origen.IMPORTACION,
        IMPORTACION,
        "SUPERMERCADO EJEMPLO",
    )
    assert guardada(cliente_dynamodb, 2) is not None


def test_deja_medio_segundo_entre_una_creacion_y_la_siguiente(invocar: Any) -> None:
    """ADR 0020, E4: dosifica las escrituras para no superar los techos de la tabla."""
    invocar(lote(evento(solicitud(1)), evento(solicitud(2)), evento(solicitud(3))))

    assert invocar.pausas == [0.5, 0.5]


def test_una_solicitud_repetida_no_es_un_fallo(
    invocar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    invocar(lote(evento(solicitud(1))))

    assert invocar(lote(evento(solicitud(1)))) == {"batchItemFailures": []}


def test_lo_borrado_a_proposito_no_se_recrea_y_no_es_un_fallo(
    invocar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    invocar(lote(evento(solicitud(1))))
    RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA).eliminar(
        USUARIO, date(2026, 11, 28), id_(1), 1
    )

    assert invocar(lote(evento(solicitud(1)))) == {"batchItemFailures": []}
    assert guardada(cliente_dynamodb, 1) is None


@pytest.mark.parametrize(
    ("caso", "malo"),
    [
        ("no es JSON", "{"),
        ("source ajeno", evento(solicitud(9), source="finanzas.transacciones")),
        ("origen que no cuadra con el source", evento(solicitud(9, origen="RECURRENTE"))),
        ("origen MANUAL", evento(solicitud(9, origen="MANUAL"))),
        ("versión del evento", evento(solicitud(9), version=2)),
        ("usuario con #", evento(solicitud(9), usuarioId="a#b")),
        ("categoría de ingreso en un gasto", evento(solicitud(9, categoria="NOMINA"))),
        ("id no determinista", evento(solicitud(9, id="6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"))),
        ("sin solicitud", evento(solicitud(9), solicitud=None)),
    ],
)
def test_solo_falla_el_mensaje_malo_y_los_demas_se_crean(
    invocar: Any, cliente_dynamodb: DynamoDBClient, caso: str, malo: Any
) -> None:
    respuesta = invocar(lote(evento(solicitud(1)), malo, evento(solicitud(2))))

    assert respuesta == {"batchItemFailures": [{"itemIdentifier": "m-1"}]}, caso
    assert guardada(cliente_dynamodb, 1) is not None
    assert guardada(cliente_dynamodb, 2) is not None


def test_los_logs_no_llevan_el_concepto_ni_el_importe(
    invocar: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    invocar(lote(evento(solicitud(1, nota="CONCEPTO SECRETO", importeCentimos=98765))))

    salida = capsys.readouterr().out
    assert "CONCEPTO SECRETO" not in salida and "98765" not in salida


def test_un_error_inesperado_solo_hace_fallar_su_mensaje(
    invocar: Any, cliente_dynamodb: DynamoDBClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Si DynamoDB falla con una solicitud, las demás del lote se crean igual: no se reintenta
    el lote entero, solo esa (ReportBatchItemFailures)."""
    invocar(lote(evento(solicitud(9))))  # crea el caso de uso (arranque en frío)
    caso = solicitudes._caso_de_uso()
    original = caso.ejecutar

    def ejecutar_o_fallar(*argumentos: Any, **por_nombre: Any) -> Any:
        if argumentos[1] == id_(2):
            raise RuntimeError("DynamoDB no responde")
        return original(*argumentos, **por_nombre)

    monkeypatch.setattr(caso, "ejecutar", ejecutar_o_fallar)

    respuesta = invocar(lote(evento(solicitud(1)), evento(solicitud(2)), evento(solicitud(3))))

    assert respuesta == {"batchItemFailures": [{"itemIdentifier": "m-1"}]}
    assert guardada(cliente_dynamodb, 1) is not None
    assert guardada(cliente_dynamodb, 3) is not None
