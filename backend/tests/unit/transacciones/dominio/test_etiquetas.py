"""Tests de la normalización de etiquetas."""

import unicodedata

import pytest

from contextos.transacciones.dominio.errores import ErrorDeCampo
from contextos.transacciones.dominio.etiquetas import (
    EtiquetaInvalida,
    normalizar_etiqueta,
    normalizar_etiquetas,
)


@pytest.mark.parametrize(
    ("texto", "esperada"),
    [
        ("viaje", "viaje"),
        ("#Viaje", "viaje"),
        ("  #Viaje Lisboa  ", "viaje-lisboa"),
        ("Viaje   Lisboa", "viaje-lisboa"),  # varios espacios → un guion
        ("Año-2026", "año-2026"),
        ("CAFÉ", "café"),
        ("ÑANDÚ", "ñandú"),
        ("pingüino", "pingüino"),
        ("a" * 30, "a" * 30),
    ],
)
def test_normaliza_una_etiqueta(texto: str, esperada: str) -> None:
    assert normalizar_etiqueta(texto) == esperada


def test_une_las_tildes_descompuestas_nfc() -> None:
    # macOS puede enviar "é" como "e" + tilde combinada (NFD). Se ve igual, pero sin
    # normalizar serían dos claves distintas en DynamoDB.
    descompuesta = unicodedata.normalize("NFD", "café")
    assert descompuesta != "café"

    assert normalizar_etiqueta(descompuesta) == "café"


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "   ",
        "#",
        "a" * 31,
        "viaje_lisboa",
        "viaje/lisboa",
        "viaje#lisboa",  # '#' solo se admite al principio
        "##viaje",
        "emoji🙂",
        "ç",  # fuera del alfabeto acordado (docs/modelo-datos.md)
    ],
)
def test_rechaza_etiquetas_que_no_cumplen_el_formato(texto: str) -> None:
    with pytest.raises(EtiquetaInvalida):
        normalizar_etiqueta(texto)


def test_normaliza_una_lista_quitando_repetidas_y_conservando_el_orden() -> None:
    resultado = normalizar_etiquetas(["#Viaje", "comida", "viaje", "COMIDA", "lisboa"])

    assert resultado == ("viaje", "comida", "lisboa")


def test_lista_vacia_o_ausente() -> None:
    assert normalizar_etiquetas([]) == ()
    assert normalizar_etiquetas(None) == ()


def test_admite_hasta_10_distintas_aunque_lleguen_mas_repetidas() -> None:
    # El límite se cuenta después de quitar las repetidas.
    textos = [f"e{n}" for n in range(10)] + ["E0", "#e1"]

    assert len(normalizar_etiquetas(textos)) == 10


def test_rechaza_mas_de_10_distintas() -> None:
    with pytest.raises(EtiquetaInvalida) as error:
        normalizar_etiquetas([f"e{n}" for n in range(11)])

    assert error.value.errores == (ErrorDeCampo("etiquetas", "Como máximo 10 etiquetas."),)


def test_dice_que_posiciones_fallan() -> None:
    with pytest.raises(EtiquetaInvalida) as error:
        normalizar_etiquetas(["bien", "mal_1", "bien-2", 7])

    assert [e.campo for e in error.value.errores] == ["etiquetas[1]", "etiquetas[3]"]


@pytest.mark.parametrize("valor", ["viaje", 7, {"a": 1}])
def test_rechaza_lo_que_no_es_una_lista(valor: object) -> None:
    # Un texto suelto es iterable: sin esta comprobación, "viaje" serían 5 etiquetas.
    with pytest.raises(EtiquetaInvalida):
        normalizar_etiquetas(valor)
