"""Tests de compartido/texto.py: caracteres que no se admiten en un texto libre."""

import pytest

from compartido.texto import tiene_caracteres_prohibidos

BIDI = ["‪", "‮", "⁦", "⁩"]
CONTROL = ["\x00", "\x08", "\x0b", "\x0c", "\x1f", "\x7f"]
SALTOS = ["\t", "\n", "\r"]


@pytest.mark.parametrize("caracter", BIDI + CONTROL)
def test_control_y_bidi_nunca(caracter: str) -> None:
    assert tiene_caracteres_prohibidos(f"a{caracter}b", multilinea=True)
    assert tiene_caracteres_prohibidos(f"a{caracter}b", multilinea=False)


@pytest.mark.parametrize("caracter", SALTOS)
def test_tabulador_y_saltos_solo_en_varias_lineas(caracter: str) -> None:
    assert not tiene_caracteres_prohibidos(f"a{caracter}b", multilinea=True)
    assert tiene_caracteres_prohibidos(f"a{caracter}b", multilinea=False)


@pytest.mark.parametrize("caracter", ["\x85", " ", " "])
def test_otros_saltos_de_linea_unicode_tampoco_en_una_linea(caracter: str) -> None:
    assert tiene_caracteres_prohibidos(f"a{caracter}b", multilinea=False)


@pytest.mark.parametrize("texto", ["Café con leche", "Súper 🛒", "Niño-ñandú 50 %", ""])
def test_texto_normal(texto: str) -> None:
    assert not tiene_caracteres_prohibidos(texto, multilinea=False)
    assert not tiene_caracteres_prohibidos(texto, multilinea=True)
