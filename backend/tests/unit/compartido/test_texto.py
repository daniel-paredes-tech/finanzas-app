"""Tests de compartido/texto.py: caracteres que no se admiten en un texto libre."""

import pytest

from compartido.texto import tiene_caracteres_prohibidos

# Escapes, no caracteres literales: son invisibles (revisión de la etapa 4, R1).
BIDI = ["\u061c", "\u200e", "\u200f", "\u202a", "\u202c", "\u202e", "\u2066", "\u2068", "\u2069"]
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


@pytest.mark.parametrize("caracter", ["\x85", "\u2028", "\u2029", "\u200b", "\ufeff"])
def test_otros_saltos_de_linea_unicode_tampoco_en_una_linea(caracter: str) -> None:
    assert tiene_caracteres_prohibidos(f"a{caracter}b", multilinea=False)


@pytest.mark.parametrize("texto", ["Café con leche", "Súper 🛒", "Niño-ñandú 50 %", ""])
def test_texto_normal(texto: str) -> None:
    assert not tiene_caracteres_prohibidos(texto, multilinea=False)
    assert not tiene_caracteres_prohibidos(texto, multilinea=True)


def test_los_emojis_compuestos_siguen_valiendo_en_un_nombre() -> None:
    # U+200D (unión de anchura cero) une los emojis de familia o de profesión.
    assert not tiene_caracteres_prohibidos(
        "Compra \U0001f468\u200d\U0001f469\u200d\U0001f467", multilinea=False
    )


@pytest.mark.parametrize("caracter", ["\x80", "\x85", "\x9b", "\x9f"])
@pytest.mark.parametrize("multilinea", [True, False])
def test_los_caracteres_de_control_c1_estan_prohibidos(caracter: str, multilinea: bool) -> None:
    """U+0080 a U+009F (mantenimiento 01; revisión de seguridad de la etapa 8, R3): son de
    control, invisibles, y U+009B (CSI) inicia secuencias de escape en algunos terminales."""
    assert tiene_caracteres_prohibidos(f"Café{caracter}", multilinea=multilinea) is True


@pytest.mark.parametrize("multilinea", [True, False])
def test_las_letras_justo_despues_de_c1_valen(multilinea: bool) -> None:
    """U+00A0 en adelante (á, é, ñ, ü, €...) son texto normal."""
    assert tiene_caracteres_prohibidos("Año: café, pingüino, 3 €", multilinea=multilinea) is False
