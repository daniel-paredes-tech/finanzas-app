"""Las listas del contrato de la API y las del dominio deben ser las mismas.

Si se añade una categoría o un método de pago en un sitio y no en el otro, la API aceptaría
valores que el dominio rechaza (500 o 400 inesperados) o al revés.
"""

from enum import StrEnum
from typing import Any

import pytest

from compartido.problemas import TipoDeProblema
from contextos.transacciones.dominio.categoria import categorias_de
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.naturaleza_gasto import NaturalezaGasto
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.tipo import Tipo


def enum_del_contrato(openapi: dict[str, Any], esquema: str) -> set[str]:
    return set(openapi["components"]["schemas"][esquema]["enum"])


@pytest.mark.parametrize(
    ("esquema", "lista"),
    [
        ("Tipo", Tipo),
        ("MetodoPago", MetodoPago),
        ("NaturalezaGasto", NaturalezaGasto),
        ("Origen", Origen),
    ],
)
def test_enums_iguales(openapi: dict[str, Any], esquema: str, lista: type[StrEnum]) -> None:
    assert enum_del_contrato(openapi, esquema) == {miembro.value for miembro in lista}


def test_categorias_por_tipo_iguales(openapi: dict[str, Any]) -> None:
    assert enum_del_contrato(openapi, "CategoriaGasto") == {
        c.value for c in categorias_de(Tipo.GASTO)
    }
    assert enum_del_contrato(openapi, "CategoriaIngreso") == {
        c.value for c in categorias_de(Tipo.INGRESO)
    }


def test_tipos_de_problema_iguales(openapi: dict[str, Any]) -> None:
    tipos = openapi["components"]["schemas"]["Problema"]["properties"]["type"]["enum"]

    assert set(tipos) == {tipo.urn for tipo in TipoDeProblema}
