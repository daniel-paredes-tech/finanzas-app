"""Tests de las listas del dominio (decisiones de la etapa 2, docs/modelo-datos.md)."""

from contextos.transacciones.dominio.categoria import Categoria, categorias_de
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.tipo import Tipo


def test_categorias_de_gasto() -> None:
    assert {c.value for c in categorias_de(Tipo.GASTO)} == {
        "VIVIENDA",
        "SUMINISTROS",
        "ALIMENTACION",
        "RESTAURANTES",
        "TRANSPORTE",
        "SALUD",
        "OCIO",
        "ROPA",
        "SUSCRIPCIONES",
        "EDUCACION",
        "REGALOS",
        "OTROS_GASTOS",
    }


def test_categorias_de_ingreso() -> None:
    assert {c.value for c in categorias_de(Tipo.INGRESO)} == {
        "NOMINA",
        "FREELANCE",
        "VENTAS",
        "REGALOS_RECIBIDOS",
        "OTROS_INGRESOS",
    }


def test_cada_categoria_es_de_un_solo_tipo_y_no_sobra_ninguna() -> None:
    gastos = categorias_de(Tipo.GASTO)
    ingresos = categorias_de(Tipo.INGRESO)

    assert not gastos & ingresos
    assert gastos | ingresos == set(Categoria)


def test_metodos_de_pago() -> None:
    assert {m.value for m in MetodoPago} == {"EFECTIVO", "TARJETA", "BIZUM", "TRANSFERENCIA"}
