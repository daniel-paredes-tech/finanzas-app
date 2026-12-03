"""Tests de ETag / If-Match para el bloqueo optimista (CLAUDE.md 3.4)."""

import pytest

from compartido.etag import FaltaIfMatch, IfMatchInvalido, etag, version_de_if_match


def test_etag_es_la_version_entre_comillas() -> None:
    assert etag(1) == '"1"'
    assert etag(42) == '"42"'


@pytest.mark.parametrize("version", [0, -1, True])
def test_etag_de_una_version_invalida(version: int) -> None:
    with pytest.raises(ValueError):
        etag(version)


@pytest.mark.parametrize(("valor", "version"), [('"1"', 1), ('"42"', 42), (' "7" ', 7)])
def test_lee_la_version_del_if_match(valor: str, version: int) -> None:
    assert version_de_if_match(valor) == version


@pytest.mark.parametrize("valor", [None, "", "   "])
def test_sin_if_match_es_falta_if_match(valor: str | None) -> None:
    # 428 Precondition Required: distinto de un If-Match mal formado (400).
    with pytest.raises(FaltaIfMatch):
        version_de_if_match(valor)


@pytest.mark.parametrize(
    "valor",
    [
        "*",  # "cualquier versión": se saltaría el bloqueo
        'W/"1"',  # ETag débil: If-Match exige comparación fuerte
        '"1", "2"',  # lista
        "1",  # sin comillas
        '"0"',
        '"01"',
        '"-1"',
        '"abc"',
        '"' + "9" * 20 + '"',  # absurdamente grande
    ],
)
def test_if_match_mal_formado(valor: str) -> None:
    with pytest.raises(IfMatchInvalido):
        version_de_if_match(valor)


def test_falta_if_match_no_es_un_if_match_invalido() -> None:
    # Se traducen a códigos distintos (428 y 400): no deben heredar uno de otro.
    assert not issubclass(FaltaIfMatch, IfMatchInvalido)
    assert not issubclass(IfMatchInvalido, FaltaIfMatch)
