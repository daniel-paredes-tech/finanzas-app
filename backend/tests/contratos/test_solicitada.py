"""Esquema de TransaccionSolicitada v1 (ADR 0005 y 0020).

Lo que piden importacion (y recurrentes en la etapa 7) a transacciones. A diferencia de los
eventos de transacción, lleva `nota` (el concepto del extracto, ADR 0020 E5) y no lleva `version`.
"""

from collections.abc import Callable
from typing import Any

import pytest

Errores = Callable[[str, Any], list[str]]
NOMBRE = "TransaccionSolicitada.v1"
ID_IMPORTACION = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"


def solicitud(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "IMP-0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0",
        "fecha": "2026-11-28",
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "moneda": "EUR",
        "categoria": "OTROS_GASTOS",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": [],
        "origen": "IMPORTACION",
        "origenId": ID_IMPORTACION,
        "nota": "SUPERMERCADO EJEMPLO",
    }
    return base | cambios


def sin(datos: dict[str, Any], *campos: str) -> dict[str, Any]:
    return {k: v for k, v in datos.items() if k not in campos}


def evento(
    sol: dict[str, Any], source: str = "finanzas.importacion", **detail: Any
) -> dict[str, Any]:
    return {
        "version": "0",
        "id": "53dc4d37-cffa-4f76-80c9-8b7d4a4d2eaa",
        "detail-type": "TransaccionSolicitada",
        "source": source,
        "account": "000000000000",
        "time": "2026-12-03T10:00:01Z",
        "region": "eu-south-2",
        "resources": [],
        "detail": {
            "version": 1,
            "idEvento": "c4ca4238a0b923820dcc509a6f75849b",
            "ocurridoEn": "2026-12-03T10:00:00Z",
            "correlationId": "JZ3K6hgYIAMEJ8g=",
            "usuarioId": "a1b2c3d4-0000-7000-8000-000000000001",
            "solicitud": sol,
        }
        | detail,
    }


@pytest.mark.parametrize(
    "sol",
    [
        pytest.param(solicitud(), id="gasto-con-concepto"),
        pytest.param(sin(solicitud(), "nota"), id="sin-nota"),
        pytest.param(
            sin(
                solicitud(tipo="INGRESO", categoria="NOMINA", metodoPago="TRANSFERENCIA"),
                "naturalezaGasto",
            ),
            id="ingreso",
        ),
        pytest.param(solicitud(nota="x" * 500), id="nota-de-500"),
    ],
)
def test_solicitudes_validas(errores_de_evento: Errores, sol: dict[str, Any]) -> None:
    assert errores_de_evento(NOMBRE, evento(sol)) == []


def test_de_recurrentes_con_su_origen(errores_de_evento: Errores) -> None:
    sol = solicitud(origen="RECURRENTE", id="REC-x-2026-12")
    assert errores_de_evento(NOMBRE, evento(sol, source="finanzas.recurrentes")) == []


@pytest.mark.parametrize(
    ("caso", "sol"),
    [
        ("con version (aún no existe)", solicitud(version=1)),
        ("origen MANUAL", solicitud(origen="MANUAL")),
        ("sin origenId", sin(solicitud(), "origenId")),
        ("nota vacía", solicitud(nota="")),
        ("nota de 501", solicitud(nota="x" * 501)),
        ("gasto sin naturaleza", sin(solicitud(), "naturalezaGasto")),
        ("gasto con categoría de ingreso", solicitud(categoria="NOMINA")),
        ("ingreso con naturaleza", solicitud(tipo="INGRESO", categoria="NOMINA")),
        ("importe 0", solicitud(importeCentimos=0)),
        ("fecha imposible", solicitud(fecha="2026-02-30")),
        ("id con #", solicitud(id="IMP-a#b")),
        ("campo de más", solicitud(SK="TX#x")),
    ],
)
def test_solicitudes_no_validas(errores_de_evento: Errores, caso: str, sol: dict[str, Any]) -> None:
    assert errores_de_evento(NOMBRE, evento(sol)), caso


def test_el_origen_va_con_su_source(errores_de_evento: Errores) -> None:
    """Importacion no puede pedir un RECURRENTE ni al revés: así un contexto no se hace pasar
    por otro."""
    assert errores_de_evento(NOMBRE, evento(solicitud(origen="RECURRENTE")))
    assert errores_de_evento(NOMBRE, evento(solicitud(), source="finanzas.recurrentes"))


def test_otro_source_no_vale(errores_de_evento: Errores) -> None:
    assert errores_de_evento(NOMBRE, evento(solicitud(), source="finanzas.transacciones"))


def test_el_detail_esta_cerrado(errores_de_evento: Errores) -> None:
    assert errores_de_evento(NOMBRE, evento(solicitud(), extra=1))
