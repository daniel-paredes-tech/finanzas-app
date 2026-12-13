"""Contrato de la API de recurrentes (ADR 0023): los esquemas aceptan y rechazan lo que deben."""

from collections.abc import Callable
from typing import Any

import pytest

Errores = Callable[[str, Any], list[str]]

ID = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"


def alquiler(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "nombre": "Alquiler",
        "tipo": "GASTO",
        "importeCentimos": 80000,
        "categoria": "VIVIENDA",
        "metodoPago": "TRANSFERENCIA",
        "naturalezaGasto": "FIJO",
        "diaDelMes": 1,
        "activo": True,
    }
    return base | cambios


def nomina(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "nombre": "Nómina",
        "tipo": "INGRESO",
        "importeCentimos": 180000,
        "categoria": "NOMINA",
        "metodoPago": "TRANSFERENCIA",
        "diaDelMes": 28,
        "activo": True,
    }
    return base | cambios


def respuesta(**cambios: Any) -> dict[str, Any]:
    base = alquiler(id=ID) | {
        "etiquetas": [],
        "ultimoMesGenerado": None,
        "version": 1,
        "creadoEn": "2026-12-09T10:00:00Z",
        "actualizadoEn": "2026-12-09T10:00:00Z",
    }
    return base | cambios


def test_acepta_altas_validas(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("RecurrenteNuevo", alquiler(id=ID)) == []
    assert errores_de_esquema("RecurrenteNuevo", nomina(id=ID)) == []
    assert errores_de_esquema("RecurrenteNuevo", nomina(id=ID, naturalezaGasto=None)) == []
    assert errores_de_esquema("RecurrenteNuevo", alquiler(id=ID, etiquetas=["#Casa"])) == []
    assert errores_de_esquema("DatosRecurrente", alquiler(diaDelMes=31, activo=False)) == []


@pytest.mark.parametrize(
    ("caso", "cuerpo"),
    [
        ("sin id", alquiler()),
        ("sin importe", {k: v for k, v in alquiler(id=ID).items() if k != "importeCentimos"}),
        ("sin método", {k: v for k, v in alquiler(id=ID).items() if k != "metodoPago"}),
        ("sin día", {k: v for k, v in alquiler(id=ID).items() if k != "diaDelMes"}),
        ("sin activo", {k: v for k, v in alquiler(id=ID).items() if k != "activo"}),
        ("día 0", alquiler(id=ID, diaDelMes=0)),
        ("día 32", alquiler(id=ID, diaDelMes=32)),
        ("gasto sin naturaleza", alquiler(id=ID, naturalezaGasto=None)),
        ("gasto con categoría de ingreso", alquiler(id=ID, categoria="NOMINA")),
        ("ingreso con naturaleza", nomina(id=ID, naturalezaGasto="FIJO")),
        ("11 etiquetas", alquiler(id=ID, etiquetas=[f"e{n}" for n in range(11)])),
        ("activo como texto", alquiler(id=ID, activo="true")),
        ("con la marca del mes", alquiler(id=ID, ultimoMesGenerado="2026-12")),
    ],
)
def test_rechaza_altas_invalidas(
    errores_de_esquema: Errores, caso: str, cuerpo: dict[str, Any]
) -> None:
    assert errores_de_esquema("RecurrenteNuevo", cuerpo), caso


def test_el_put_no_admite_id(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("DatosRecurrente", alquiler(id=ID))


def test_acepta_respuestas_validas(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("Recurrente", respuesta()) == []
    assert errores_de_esquema("Recurrente", respuesta(ultimoMesGenerado="2026-12")) == []
    assert errores_de_esquema("Recurrente", respuesta(etiquetas=["casa", "luz"])) == []
    ingreso = nomina(id=ID, naturalezaGasto=None) | {
        k: v for k, v in respuesta().items() if k not in alquiler(id=ID)
    }
    assert errores_de_esquema("Recurrente", ingreso) == []
    assert errores_de_esquema("ListaDeRecurrentes", {"recurrentes": [respuesta()] * 40}) == []


@pytest.mark.parametrize(
    ("caso", "cuerpo"),
    [
        (
            "sin la marca del mes",
            {k: v for k, v in respuesta().items() if k != "ultimoMesGenerado"},
        ),
        ("marca que no es un mes", respuesta(ultimoMesGenerado="2026-12-01")),
        ("con un atributo de DynamoDB", respuesta(GSI1PK="REC#DIA#01")),
        ("nombre de más de 40", respuesta(nombre="x" * 41)),
        ("sin etiquetas", {k: v for k, v in respuesta().items() if k != "etiquetas"}),
        ("etiqueta sin normalizar", respuesta(etiquetas=["#Casa"])),
    ],
)
def test_rechaza_respuestas_invalidas(
    errores_de_esquema: Errores, caso: str, cuerpo: dict[str, Any]
) -> None:
    assert errores_de_esquema("Recurrente", cuerpo), caso


def test_el_listado_tiene_el_tope_de_lectura(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("ListaDeRecurrentes", {"recurrentes": [respuesta()] * 41})
