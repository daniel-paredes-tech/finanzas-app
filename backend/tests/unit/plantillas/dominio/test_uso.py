"""El uso de una plantilla: qué transacción la usó y en qué versión (ADR 0018)."""

import pytest

from contextos.plantillas.dominio.errores import UsoInvalido
from contextos.plantillas.dominio.uso import UsoDePlantilla

PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
TX = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"


def test_un_uso_valido() -> None:
    uso = UsoDePlantilla(id_plantilla=PLANTILLA, id_transaccion=TX, version_tx=2)

    assert (uso.id_plantilla, uso.id_transaccion, uso.version_tx) == (PLANTILLA, TX, 2)


@pytest.mark.parametrize("id_", ["", "con#almohadilla", "con espacio", "x" * 129, None, 7])
def test_los_ids_son_ids_opacos_sin_almohadilla(id_: object) -> None:
    """Forman parte de la SK (`USOPLANTILLA#<plantilla>#<tx>`): un `#` crearía claves ambiguas."""
    with pytest.raises(UsoInvalido):
        UsoDePlantilla(id_plantilla=id_, id_transaccion=TX, version_tx=1)  # type: ignore[arg-type]
    with pytest.raises(UsoInvalido):
        UsoDePlantilla(id_plantilla=PLANTILLA, id_transaccion=id_, version_tx=1)  # type: ignore[arg-type]


@pytest.mark.parametrize("version", [0, -1, True, 1.0, "1"])
def test_la_version_es_un_entero_desde_1(version: object) -> None:
    with pytest.raises(UsoInvalido):
        UsoDePlantilla(id_plantilla=PLANTILLA, id_transaccion=TX, version_tx=version)  # type: ignore[arg-type]


def test_el_mensaje_no_lleva_los_ids() -> None:
    with pytest.raises(UsoInvalido) as error:
        UsoDePlantilla(id_plantilla="malo#id", id_transaccion=TX, version_tx=1)

    assert "malo" not in str(error.value)
