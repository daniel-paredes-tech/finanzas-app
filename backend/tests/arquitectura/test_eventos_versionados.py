"""Fitness function de los esquemas de eventos (ADR 0035): FF-11.

CLAUDE.md 3.4: los eventos llevan `version` en su cuerpo (`detail.version`) y su esquema está
versionado en `contratos/eventos/`. Todo `<Nombre>.v<N>.json` (salvo `comun`) fija
`detail-type = Nombre`, `detail.version = N` y un `detail` cerrado (`unevaluatedProperties: false`).
`test_eventos.py` solo lo comprobaba para los tres eventos de transacciones.
"""

import re
from pathlib import Path
from typing import Any

from tests.arquitectura.analisis import CONTRATOS, leer_json

NOMBRE_DE_ARCHIVO = re.compile(r"^(?P<nombre>[A-Z][A-Za-z0-9]*)\.v(?P<version>[1-9][0-9]*)\.json$")


def esquemas_de_eventos() -> list[Path]:
    todos = sorted((CONTRATOS / "eventos").glob("*.json"))
    return [ruta for ruta in todos if not ruta.name.startswith("comun.")]


def problemas_de_evento(archivo: str, esquema: dict[str, Any]) -> list[str]:
    encontrado = NOMBRE_DE_ARCHIVO.match(archivo)
    if encontrado is None:
        return [f"{archivo}: el nombre debe ser <Nombre>.v<N>.json"]
    nombre, version = encontrado.group("nombre"), int(encontrado.group("version"))
    propiedades = esquema.get("properties", {})
    problemas = []
    if propiedades.get("detail-type", {}).get("const") != nombre:
        problemas.append(f"{archivo}: detail-type debe fijar const {nombre!r}")
    detalle = propiedades.get("detail", {})
    if detalle.get("properties", {}).get("version", {}).get("const") != version:
        problemas.append(f"{archivo}: detail.version debe fijar const {version}")
    cerrado = detalle.get("unevaluatedProperties") is False
    if not cerrado and detalle.get("additionalProperties") is not False:
        problemas.append(f"{archivo}: detail debe estar cerrado (unevaluatedProperties: false)")
    return problemas


def test_todos_los_eventos_fijan_su_nombre_su_version_y_cierran_el_detalle() -> None:
    """FF-11 (CLAUDE.md 3.4): el contrato de cada evento dice qué versión es."""
    archivos = esquemas_de_eventos()
    assert len(archivos) >= 5
    problemas = []
    for archivo in archivos:
        problemas += problemas_de_evento(archivo.name, leer_json(archivo))

    assert not problemas, "\n".join(problemas)


def _evento(version: Any = 2, cerrado: bool = True, tipo: str = "X") -> dict[str, Any]:
    detalle: dict[str, Any] = {"type": "object", "properties": {"version": {"const": version}}}
    if cerrado:
        detalle["unevaluatedProperties"] = False
    return {"properties": {"detail-type": {"const": tipo}, "detail": detalle}}


def test_el_comprobador_admite_un_esquema_correcto() -> None:
    assert problemas_de_evento("X.v2.json", _evento()) == []


def test_el_comprobador_detecta_una_version_que_no_es_la_del_archivo() -> None:
    assert problemas_de_evento("X.v2.json", _evento(version=1)) == [
        "X.v2.json: detail.version debe fijar const 2"
    ]


def test_el_comprobador_detecta_un_detalle_sin_cerrar() -> None:
    assert problemas_de_evento("X.v2.json", _evento(cerrado=False)) == [
        "X.v2.json: detail debe estar cerrado (unevaluatedProperties: false)"
    ]


def test_el_comprobador_detecta_un_detail_type_distinto_del_archivo() -> None:
    assert problemas_de_evento("X.v2.json", _evento(tipo="Y")) == [
        "X.v2.json: detail-type debe fijar const 'X'"
    ]


def test_el_comprobador_detecta_un_nombre_de_archivo_sin_version() -> None:
    assert problemas_de_evento("X.json", _evento()) == [
        "X.json: el nombre debe ser <Nombre>.v<N>.json"
    ]
    assert problemas_de_evento("X.v0.json", _evento())
