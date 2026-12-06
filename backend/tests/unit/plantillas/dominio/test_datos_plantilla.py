"""Tests de DatosPlantilla: los campos de una plantilla y sus reglas (ADR 0012)."""

import pytest

from compartido.dinero import Dinero
from contextos.plantillas.dominio.categoria import Categoria
from contextos.plantillas.dominio.datos_plantilla import DatosPlantilla
from contextos.plantillas.dominio.errores import PlantillaInvalida
from contextos.plantillas.dominio.metodo_pago import MetodoPago
from contextos.plantillas.dominio.naturaleza_gasto import NaturalezaGasto
from contextos.plantillas.dominio.tipo import Tipo
from tests.unit.plantillas.aplicacion.fabricas import datos


def campos_con_error(**cambios: object) -> list[str]:
    with pytest.raises(PlantillaInvalida) as error:
        datos(**cambios)
    return [e.campo for e in error.value.errores]


def test_un_gasto_completo() -> None:
    plantilla = datos(nombre="  Café  ", etiquetas=["#Desayuno", "desayuno"])

    assert plantilla.nombre == "Café"
    assert plantilla.tipo is Tipo.GASTO
    assert plantilla.importe == Dinero(150, "EUR")
    assert plantilla.categoria is Categoria.RESTAURANTES
    assert plantilla.metodo_pago is MetodoPago.TARJETA
    assert plantilla.naturaleza_gasto is NaturalezaGasto.VARIABLE
    assert plantilla.etiquetas == ("desayuno",)
    assert plantilla.orden == 0


def test_importe_y_metodo_son_opcionales() -> None:
    # Sin importe, el toque abre el formulario relleno; sin método, el cliente pone el último.
    plantilla = datos(importe_centimos=None, metodo_pago=None)

    assert (plantilla.importe, plantilla.metodo_pago) == (None, None)


def test_un_ingreso_sin_naturaleza_ni_etiquetas_y_orden_por_defecto() -> None:
    plantilla = datos(
        nombre="Nómina",
        tipo="INGRESO",
        categoria="NOMINA",
        naturaleza_gasto=None,
        etiquetas=None,
        orden=None,
    )

    assert (plantilla.naturaleza_gasto, plantilla.etiquetas, plantilla.orden) == (None, (), 0)


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"nombre": None}, "nombre"),
        ({"nombre": ""}, "nombre"),
        ({"nombre": "   "}, "nombre"),
        ({"nombre": "x" * 41}, "nombre"),
        ({"nombre": "Café\ncon leche"}, "nombre"),
        ({"nombre": "Café\u202e"}, "nombre"),
        ({"importe_centimos": 0}, "importe_centimos"),
        ({"importe_centimos": 100_000_001}, "importe_centimos"),
        ({"importe_centimos": True}, "importe_centimos"),
        ({"importe_centimos": 1.5}, "importe_centimos"),
        ({"tipo": "TRASPASO"}, "tipo"),
        ({"categoria": "NOMINA"}, "categoria"),
        ({"metodo_pago": "DOMICILIACION"}, "metodo_pago"),
        ({"naturaleza_gasto": None}, "naturaleza_gasto"),
        ({"etiquetas": ["mal_formada"]}, "etiquetas[0]"),
        ({"orden": -1}, "orden"),
        ({"orden": 1000}, "orden"),
        ({"orden": True}, "orden"),
        ({"orden": "1"}, "orden"),
    ],
)
def test_reglas(cambios: dict[str, object], campo: str) -> None:
    assert campos_con_error(**cambios) == [campo]


def test_un_ingreso_no_lleva_naturaleza() -> None:
    assert campos_con_error(tipo="INGRESO", categoria="NOMINA") == ["naturaleza_gasto"]


def test_el_nombre_se_mide_sin_los_espacios_de_los_lados() -> None:
    assert datos(nombre=f"  {'x' * 40}  ").nombre == "x" * 40


def test_devuelve_todos_los_errores_a_la_vez() -> None:
    assert campos_con_error(nombre="", importe_centimos=0, orden=-1) == [
        "nombre",
        "importe_centimos",
        "orden",
    ]


def test_el_constructor_comprueba_las_mismas_invariantes() -> None:
    # Por ningún camino (p. ej. un ítem leído de DynamoDB) se crea uno inválido.
    with pytest.raises(PlantillaInvalida):
        DatosPlantilla(
            nombre=" Café",
            tipo=Tipo.INGRESO,
            importe=Dinero(0, "EUR"),
            categoria=Categoria.OCIO,
            metodo_pago=None,
            naturaleza_gasto=NaturalezaGasto.FIJO,
            etiquetas=("#Sin-normalizar",),
            orden=5000,
        )
