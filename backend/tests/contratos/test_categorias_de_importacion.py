"""La copia de las categorías de importacion (ADR 0020, E1) debe coincidir con el contrato de la
API (los códigos) y con la web (los nombres): la persona escribe en el CSV el nombre que ve en la
pantalla. Si se añade o se renombra una categoría en un sitio y no en otro, este test lo ve.
"""

import re
from pathlib import Path
from typing import Any

from contextos.importacion.dominio.categorias import CATEGORIAS_GASTO, CATEGORIAS_INGRESO

CATALOGOS_WEB = (
    Path(__file__).resolve().parents[3] / "frontend" / "src" / "dominio" / "catalogos.ts"
)


def nombres_de_la_web(lista: str) -> dict[str, str]:
    """{valor: nombre} de la constante `lista` de catalogos.ts (p. ej. CATEGORIAS_GASTO)."""
    codigo = CATALOGOS_WEB.read_text(encoding="utf-8")
    bloque = re.search(rf"export const {lista} = \[(.*?)\]", codigo, re.DOTALL)
    assert bloque is not None, f"No encuentro {lista} en {CATALOGOS_WEB.name}"
    pares = re.findall(r'valor: "([A-Z_]+)", nombre: "([^"]+)"', bloque.group(1))
    return dict(pares)


def test_los_codigos_son_los_del_contrato(openapi: dict[str, Any]) -> None:
    esquemas = openapi["components"]["schemas"]
    assert set(CATEGORIAS_GASTO) == set(esquemas["CategoriaGasto"]["enum"])
    assert set(CATEGORIAS_INGRESO) == set(esquemas["CategoriaIngreso"]["enum"])


def test_los_nombres_son_los_de_la_web() -> None:
    assert dict(CATEGORIAS_GASTO) == nombres_de_la_web("CATEGORIAS_GASTO")
    assert dict(CATEGORIAS_INGRESO) == nombres_de_la_web("CATEGORIAS_INGRESO")
