"""`finanzas-solicitudes-transacciones` con eventos de portabilidad (mejora 05; ADR 0005 enmendado).

Mismo handler, mismos lotes de SQS y moto que `test_solicitudes.py`: aquí, el origen nuevo
`finanzas.portabilidad` (cualquier origen, `MANUAL` sin `origenId`, siempre con guarda `TXID#`).
"""

import json
from collections.abc import Iterator
from datetime import date
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

# Las variables de Powertools (Tracer y Metrics las leen al crearse) las fija `conftest.py` de
# esta carpeta antes de que pytest importe este módulo.
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.entrada import solicitudes
from contextos.transacciones.infraestructura.repositorio_dynamodb import (
    RepositorioDeTransaccionesDynamoDB,
)
from tests.integracion.transacciones.conftest import ContextoFalso

TABLA = "finanzas-datos-test"
USUARIO = "a1b2c3d4-0000-7000-8000-000000000001"
UUID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"
PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
IMP = "IMP-" + "0f" * 32
REC = f"REC-{PLANTILLA}-2026-12"
DIA = date(2026, 11, 28)


def solicitud(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": UUID,
        "fecha": "2026-11-28",
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "moneda": "EUR",
        "categoria": "OTROS_GASTOS",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["viaje"],
        "origen": "MANUAL",
        "nota": "Cena con amigos",
    }
    return base | cambios


def evento(sol: dict[str, Any], source: str = "finanzas.portabilidad") -> dict[str, Any]:
    return {
        "id": "eb-1",
        "detail-type": "TransaccionSolicitada",
        "source": source,
        "detail": {
            "version": 1,
            "idEvento": "e-1",
            "ocurridoEn": "2026-12-20T10:00:00Z",
            "correlationId": "c-importacion",
            "usuarioId": USUARIO,
            "solicitud": sol,
        },
    }


def lote(*eventos: dict[str, Any]) -> dict[str, Any]:
    return {
        "Records": [
            {"messageId": f"m-{i}", "body": json.dumps(e), "eventSource": "aws:sqs"}
            for i, e in enumerate(eventos)
        ]
    }


@pytest.fixture
def invocar(tabla_datos: Table, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setattr(solicitudes, "dormir", lambda _: None)
    solicitudes._caso_de_uso.cache_clear()

    def llamar(e: dict[str, Any]) -> dict[str, Any]:
        contexto = ContextoFalso(function_name="finanzas-solicitudes-transacciones")
        respuesta: dict[str, Any] = solicitudes.handler(e, contexto)
        return respuesta

    yield llamar
    solicitudes._caso_de_uso.cache_clear()


def guardada(cliente: DynamoDBClient, id_: str = UUID) -> Any:
    return RepositorioDeTransaccionesDynamoDB(cliente, TABLA).obtener(USUARIO, DIA, id_)


@pytest.mark.parametrize(
    ("id_", "origen", "origen_id"),
    [
        (UUID, "MANUAL", None),
        (UUID, "PLANTILLA", PLANTILLA),
        (UUID, "TICKET", UUID),
        (REC, "RECURRENTE", PLANTILLA),
        (IMP, "IMPORTACION", PLANTILLA),
    ],
)
def test_crea_cada_origen_con_su_id_su_origen_id_y_su_nota(
    invocar: Any, cliente_dynamodb: DynamoDBClient, id_: str, origen: str, origen_id: str | None
) -> None:
    extra = {} if origen_id is None else {"origenId": origen_id}

    respuesta = invocar(lote(evento(solicitud(id=id_, origen=origen, **extra))))

    assert respuesta == {"batchItemFailures": []}
    creada = guardada(cliente_dynamodb, id_)
    assert creada is not None
    assert (creada.origen, creada.origen_id) == (Origen[origen], origen_id)
    assert creada.datos.nota == "Cena con amigos" and creada.version == 1


def test_una_solicitud_repetida_no_duplica_ni_es_un_fallo(
    invocar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    invocar(lote(evento(solicitud())))

    assert invocar(lote(evento(solicitud()))) == {"batchItemFailures": []}


def test_una_manual_borrada_no_se_recrea_al_reimportar(
    invocar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    """Reimportar nunca duplica: también las manuales dejan guarda `TXID#`."""
    invocar(lote(evento(solicitud())))
    RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA).eliminar(USUARIO, DIA, UUID, 1)

    assert invocar(lote(evento(solicitud()))) == {"batchItemFailures": []}
    assert guardada(cliente_dynamodb) is None


def test_una_manual_movida_de_fecha_no_se_duplica_al_reimportar(
    invocar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    invocar(lote(evento(solicitud())))
    movida = solicitud(fecha="2026-12-01")

    assert invocar(lote(evento(movida))) == {"batchItemFailures": []}
    assert (
        RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA).obtener(
            USUARIO, date(2026, 12, 1), UUID
        )
        is None
    )


@pytest.mark.parametrize(
    ("caso", "malo"),
    [
        ("REC- con MANUAL", evento(solicitud(id=REC))),
        ("IMP- con PLANTILLA", evento(solicitud(id=IMP, origen="PLANTILLA", origenId=PLANTILLA))),
        ("UUID con RECURRENTE", evento(solicitud(origen="RECURRENTE", origenId=PLANTILLA))),
        ("PLANTILLA sin origenId", evento(solicitud(origen="PLANTILLA"))),
        ("MANUAL con origenId", evento(solicitud(origenId=PLANTILLA))),
        ("importacion pidiendo MANUAL", evento(solicitud(), source="finanzas.importacion")),
        ("recurrentes pidiendo MANUAL", evento(solicitud(), source="finanzas.recurrentes")),
        ("categoría de ingreso en un gasto", evento(solicitud(categoria="NOMINA"))),
    ],
)
def test_solo_falla_el_mensaje_malo_y_los_demas_se_crean(
    invocar: Any, cliente_dynamodb: DynamoDBClient, caso: str, malo: dict[str, Any]
) -> None:
    primero = solicitud(id="1f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f")
    ultimo = solicitud(id="2f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f")

    respuesta = invocar(lote(evento(primero), malo, evento(ultimo)))

    assert respuesta == {"batchItemFailures": [{"itemIdentifier": "m-1"}]}, caso
    assert guardada(cliente_dynamodb, primero["id"]) is not None
    assert guardada(cliente_dynamodb, ultimo["id"]) is not None


def test_los_logs_no_llevan_la_nota_ni_el_importe(
    invocar: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    invocar(lote(evento(solicitud(nota="CONCEPTO SECRETO", importeCentimos=98765))))
    invocar(lote(evento(solicitud(id=REC, nota="CONCEPTO SECRETO"))))  # un fallo también

    salida = capsys.readouterr().out
    assert "CONCEPTO SECRETO" not in salida and "98765" not in salida
