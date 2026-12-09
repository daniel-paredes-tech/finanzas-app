"""Lectura de la petición HTTP de presupuestos en el borde (CLAUDE.md, sección 4).

Lo de este contexto: la categoría de la ruta, el cuerpo y las condiciones del `PUT` que crea o
cambia (ADR 0022). Las piezas comunes están en `compartido/peticion_http.py`; las reglas del
límite, en el dominio.
"""

from collections.abc import Mapping
from typing import Any

from compartido.peticion_http import PeticionInvalida, comprobar_campos, version_esperada
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto

CAMPOS = frozenset({"limiteMensualCentimos"})


def categoria_de_ruta(texto: str) -> CategoriaGasto:
    categoria = CategoriaGasto.desde_texto(texto)
    if categoria is None:
        raise PeticionInvalida(("categoria", "Debe ser una categoría de gasto."))
    return categoria


def version_del_put(cabeceras: Mapping[str, str]) -> int | None:
    """None si el `PUT` crea (`If-None-Match: *`); si cambia, la versión de `If-Match`.

    Sin ninguna de las dos, `FaltaIfMatch` (428) sale de `version_esperada`.
    """
    if_none_match = cabeceras.get("if-none-match")
    if if_none_match is None:
        return version_esperada(cabeceras)
    if "if-match" in cabeceras:
        raise PeticionInvalida(("If-None-Match", "No se admite junto con If-Match."))
    if if_none_match.strip() != "*":
        raise PeticionInvalida(("If-None-Match", "Solo se admite *."))
    return None


def limite_de_cuerpo(cuerpo: Mapping[str, Any]) -> Any:
    """El valor tal cual: si no es un entero válido, lo rechaza el dominio (400)."""
    comprobar_campos(cuerpo, CAMPOS, frozenset())
    return cuerpo["limiteMensualCentimos"]
