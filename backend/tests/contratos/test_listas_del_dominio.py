"""Las listas del contrato de la API y las del dominio deben ser las mismas.

Si se añade una categoría o un método de pago en un sitio y no en el otro, la API aceptaría
valores que el dominio rechaza (500 o 400 inesperados) o al revés.
"""

from enum import StrEnum
from typing import Any

import pytest

from compartido.problemas import TipoDeProblema
from contextos.plantillas.dominio import categoria as categoria_plantillas
from contextos.plantillas.dominio.metodo_pago import MetodoPago as MetodoPagoPlantillas
from contextos.plantillas.dominio.naturaleza_gasto import (
    NaturalezaGasto as NaturalezaGastoPlantillas,
)
from contextos.plantillas.dominio.tipo import Tipo as TipoPlantillas
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto as CategoriaPresupuestos
from contextos.recurrentes.dominio import categoria as categoria_recurrentes
from contextos.recurrentes.dominio.metodo_pago import MetodoPago as MetodoPagoRecurrentes
from contextos.recurrentes.dominio.naturaleza_gasto import (
    NaturalezaGasto as NaturalezaGastoRecurrentes,
)
from contextos.recurrentes.dominio.tipo import Tipo as TipoRecurrentes
from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto as CategoriaResumenIA
from contextos.tickets.dominio.categoria import CategoriaGasto as CategoriaTickets
from contextos.tickets.dominio.metodo_pago import MetodoPagoDeTicket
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
        # Las copias de plantillas (ADR 0012): mismas listas que el contrato.
        ("Tipo", TipoPlantillas),
        ("MetodoPago", MetodoPagoPlantillas),
        ("NaturalezaGasto", NaturalezaGastoPlantillas),
        # La copia de presupuestos (ADR 0022): solo las categorías de gasto.
        ("CategoriaGasto", CategoriaPresupuestos),
        # Las copias de recurrentes (ADR 0023).
        ("Tipo", TipoRecurrentes),
        ("MetodoPago", MetodoPagoRecurrentes),
        ("NaturalezaGasto", NaturalezaGastoRecurrentes),
        # Las copias de tickets (ADR 0024): las categorías de gasto y lo que dice un ticket.
        ("CategoriaGasto", CategoriaTickets),
        ("MetodoPagoDeTicket", MetodoPagoDeTicket),
        # La copia de resumen-ia (ADR 0026): las categorías de gasto, para elegir las principales.
        ("CategoriaGasto", CategoriaResumenIA),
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


def test_categorias_por_tipo_de_plantillas_iguales(openapi: dict[str, Any]) -> None:
    for tipo, esquema in (
        (TipoPlantillas.GASTO, "CategoriaGasto"),
        (TipoPlantillas.INGRESO, "CategoriaIngreso"),
    ):
        assert enum_del_contrato(openapi, esquema) == {
            c.value for c in categoria_plantillas.categorias_de(tipo)
        }


def test_tipos_de_problema_iguales(openapi: dict[str, Any]) -> None:
    tipos = openapi["components"]["schemas"]["Problema"]["properties"]["type"]["enum"]

    assert set(tipos) == {tipo.urn for tipo in TipoDeProblema}


def test_categorias_por_tipo_de_recurrentes_iguales(openapi: dict[str, Any]) -> None:
    for tipo, esquema in (
        (TipoRecurrentes.GASTO, "CategoriaGasto"),
        (TipoRecurrentes.INGRESO, "CategoriaIngreso"),
    ):
        assert enum_del_contrato(openapi, esquema) == {
            c.value for c in categoria_recurrentes.categorias_de(tipo)
        }
