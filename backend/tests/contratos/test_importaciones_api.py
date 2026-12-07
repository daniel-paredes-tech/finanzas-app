"""Esquemas de la API de importaciones (ADR 0020), con ejemplos válidos e inválidos."""

from collections.abc import Callable
from typing import Any

import pytest

Errores = Callable[[str, Any], list[str]]
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"


def importacion(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": ID,
        "estado": "COMPLETADA",
        "creadaEn": "2026-12-07T10:00:00Z",
        "filasTotales": 3,
        "nuevas": 2,
        "yaImportadas": 0,
        "posiblesDuplicadas": [
            {
                "fila": 3,
                "fecha": "2026-11-28",
                "importeCentimos": 1250,
                "concepto": "SUPERMERCADO",
                "parecidaA": "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f",
            }
        ],
        "errores": [{"fila": 4, "motivo": "La fecha no es válida."}],
        "motivoRechazo": None,
    }
    return base | cambios


def test_una_importacion_completada(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("Importacion", importacion()) == []


def test_una_importacion_rechazada(errores_de_esquema: Errores) -> None:
    rechazada = importacion(
        estado="RECHAZADA",
        filasTotales=0,
        nuevas=0,
        posiblesDuplicadas=[],
        errores=[],
        motivoRechazo="El archivo tiene más de 500 filas.",
    )
    assert errores_de_esquema("Importacion", rechazada) == []


@pytest.mark.parametrize(
    ("caso", "datos"),
    [
        ("estado desconocido", importacion(estado="HECHA")),
        ("más de 500 filas", importacion(filasTotales=501)),
        ("fila 1 (la cabecera)", importacion(errores=[{"fila": 1, "motivo": "x"}])),
        ("sin motivoRechazo", {k: v for k, v in importacion().items() if k != "motivoRechazo"}),
        ("campo de más", importacion(SK="IMPORT#x")),
    ],
)
def test_importaciones_no_validas(errores_de_esquema: Errores, caso: str, datos: Any) -> None:
    assert errores_de_esquema("Importacion", datos), caso


def test_la_url_de_subida(errores_de_esquema: Errores) -> None:
    url = {
        "id": ID,
        "url": "https://finanzas-importaciones-x.s3.eu-south-2.amazonaws.com/",
        "campos": {"key": f"usuario/{ID}.csv", "policy": "e30=", "x-amz-signature": "abc"},
        "caducaEn": "2026-12-07T10:15:00Z",
        "tamanoMaximoBytes": 1048576,
    }
    assert errores_de_esquema("UrlDeSubida", url) == []
    assert errores_de_esquema("UrlDeSubida", url | {"url": "http://inseguro"})
    assert errores_de_esquema("UrlDeSubida", url | {"tamanoMaximoBytes": 2})


def test_la_peticion_solo_lleva_el_id(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("ImportacionNueva", {"id": ID}) == []
    assert errores_de_esquema("ImportacionNueva", {"id": ID, "usuario": "otro"})
    assert errores_de_esquema("ImportacionNueva", {"id": "no-uuid"})
