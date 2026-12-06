"""Tests de la entidad Plantilla: identidad, versión y ciclo de vida."""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from contextos.plantillas.dominio.errores import PlantillaInvalida
from contextos.plantillas.dominio.plantilla import MAX_PLANTILLAS_POR_USUARIO, Plantilla
from tests.unit.plantillas.aplicacion.fabricas import ID, datos

AHORA = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
LUEGO = AHORA + timedelta(minutes=5)


def test_crear_da_la_version_1() -> None:
    plantilla = Plantilla.crear(ID, datos(), AHORA)

    assert (plantilla.id, plantilla.version) == (ID, 1)
    assert plantilla.creado_en == plantilla.actualizado_en == AHORA


@pytest.mark.parametrize("id_", ["tpl-1", ID.upper(), "", f"{ID}\n"])
def test_el_id_es_un_uuid_v4(id_: str) -> None:
    with pytest.raises(PlantillaInvalida):
        Plantilla.crear(id_, datos(), AHORA)


def test_editar_sube_la_version_y_conserva_id_y_creacion() -> None:
    original = Plantilla.crear(ID, datos(), AHORA)

    editada = original.editar(datos(nombre="Café con leche"), LUEGO)

    assert editada.datos.nombre == "Café con leche"
    assert (editada.id, editada.version, editada.creado_en) == (ID, 2, AHORA)
    assert editada.actualizado_en == LUEGO
    assert original.version == 1


@pytest.mark.parametrize(
    "instante",
    [
        datetime(2026, 12, 6, 10, 0),
        datetime(2026, 12, 6, 11, 0, tzinfo=timezone(timedelta(hours=1))),
    ],
)
def test_los_instantes_deben_estar_en_utc(instante: datetime) -> None:
    with pytest.raises(PlantillaInvalida):
        Plantilla.crear(ID, datos(), instante)


@pytest.mark.parametrize("version", [0, -1, True])
def test_la_version_es_un_entero_desde_1(version: int) -> None:
    with pytest.raises(PlantillaInvalida):
        Plantilla(id=ID, datos=datos(), version=version, creado_en=AHORA, actualizado_en=AHORA)


def test_actualizado_no_puede_ser_anterior_a_creado() -> None:
    with pytest.raises(PlantillaInvalida):
        Plantilla(id=ID, datos=datos(), version=1, creado_en=LUEGO, actualizado_en=AHORA)


def test_el_limite_es_de_30() -> None:
    assert MAX_PLANTILLAS_POR_USUARIO == 30
