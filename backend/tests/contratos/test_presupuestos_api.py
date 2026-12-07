"""Contrato de la API de presupuestos (ADR 0022): los esquemas aceptan y rechazan lo que deben."""

from collections.abc import Callable
from typing import Any

import pytest

# La firma del fixture errores_de_esquema (tests/conftest.py).
Errores = Callable[[str, Any], list[str]]


def presupuesto(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "categoria": "RESTAURANTES",
        "limiteMensualCentimos": 20000,
        "version": 1,
        "creadoEn": "2026-12-08T10:00:00Z",
        "actualizadoEn": "2026-12-08T10:00:00Z",
    }
    return base | cambios


def test_acepta_datos_validos(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("DatosPresupuesto", {"limiteMensualCentimos": 1}) == []
    assert errores_de_esquema("DatosPresupuesto", {"limiteMensualCentimos": 100_000_000}) == []


@pytest.mark.parametrize(
    ("caso", "cuerpo"),
    [
        ("vacío", {}),
        ("límite cero", {"limiteMensualCentimos": 0}),
        ("límite negativo", {"limiteMensualCentimos": -100}),
        ("límite de más", {"limiteMensualCentimos": 100_000_001}),
        ("límite con decimales", {"limiteMensualCentimos": 12.5}),
        ("límite como texto", {"limiteMensualCentimos": "200"}),
        ("categoría en el cuerpo", {"limiteMensualCentimos": 200, "categoria": "OCIO"}),
        ("versión elegida por el cliente", {"limiteMensualCentimos": 200, "version": 2}),
    ],
)
def test_rechaza_datos_invalidos(
    errores_de_esquema: Errores, caso: str, cuerpo: dict[str, Any]
) -> None:
    assert errores_de_esquema("DatosPresupuesto", cuerpo), caso


def test_acepta_un_presupuesto_de_respuesta(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("Presupuesto", presupuesto()) == []
    assert errores_de_esquema("ListaDePresupuestos", {"presupuestos": []}) == []
    assert errores_de_esquema("ListaDePresupuestos", {"presupuestos": [presupuesto()] * 12}) == []


@pytest.mark.parametrize(
    ("caso", "cuerpo"),
    [
        ("categoría de ingreso", presupuesto(categoria="NOMINA")),
        ("sin versión", {k: v for k, v in presupuesto().items() if k != "version"}),
        ("con un atributo de DynamoDB", presupuesto(SK="BUDGET#RESTAURANTES")),
        ("con la marca de aviso", presupuesto(ultimoAvisoMes="2026-12")),
    ],
)
def test_rechaza_un_presupuesto_de_respuesta_invalido(
    errores_de_esquema: Errores, caso: str, cuerpo: dict[str, Any]
) -> None:
    assert errores_de_esquema("Presupuesto", cuerpo), caso


def test_como_mucho_un_presupuesto_por_categoria_de_gasto(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("ListaDePresupuestos", {"presupuestos": [presupuesto()] * 13})
