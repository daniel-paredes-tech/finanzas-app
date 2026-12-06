"""Tests de ObtenerPlantilla, EditarPlantilla y EliminarPlantilla (bloqueo optimista)."""

from datetime import timedelta

import pytest

from contextos.plantillas.aplicacion.crear_plantilla import CrearPlantilla
from contextos.plantillas.aplicacion.editar_plantilla import EditarPlantilla
from contextos.plantillas.aplicacion.eliminar_plantilla import EliminarPlantilla
from contextos.plantillas.aplicacion.obtener_plantilla import ObtenerPlantilla
from contextos.plantillas.dominio.errores import PlantillaNoEncontrada, VersionDistinta
from tests.unit.plantillas.aplicacion.fabricas import (
    ID,
    INICIO,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
)
from tests.unit.plantillas.repositorio_en_memoria import RepositorioEnMemoria


def preparar() -> tuple[RepositorioEnMemoria, RelojFalso]:
    repositorio = RepositorioEnMemoria()
    reloj = RelojFalso()
    CrearPlantilla(repositorio, reloj).ejecutar(USUARIO, ID, datos())
    return repositorio, reloj


def test_obtener() -> None:
    repositorio, _ = preparar()

    assert ObtenerPlantilla(repositorio).ejecutar(USUARIO, ID).id == ID


def test_la_de_otro_usuario_no_existe() -> None:
    repositorio, _ = preparar()

    with pytest.raises(PlantillaNoEncontrada):
        ObtenerPlantilla(repositorio).ejecutar(OTRO_USUARIO, ID)


def test_editar_con_la_version_actual() -> None:
    repositorio, reloj = preparar()

    editada = EditarPlantilla(repositorio, reloj).ejecutar(USUARIO, ID, 1, datos(orden=3))

    assert (editada.version, editada.datos.orden) == (2, 3)
    assert editada.creado_en == INICIO
    assert editada.actualizado_en == INICIO + timedelta(minutes=1)
    assert repositorio.obtener(USUARIO, ID) == editada


def test_editar_con_una_version_vieja_no_escribe() -> None:
    repositorio, reloj = preparar()
    editar = EditarPlantilla(repositorio, reloj)
    editar.ejecutar(USUARIO, ID, 1, datos(orden=3))
    escrituras = repositorio.escrituras

    with pytest.raises(VersionDistinta):
        editar.ejecutar(USUARIO, ID, 1, datos(orden=7))

    assert repositorio.escrituras == escrituras
    assert repositorio.items[(USUARIO, ID)].datos.orden == 3


def test_editar_lo_que_no_existe() -> None:
    repositorio, reloj = preparar()

    with pytest.raises(PlantillaNoEncontrada):
        EditarPlantilla(repositorio, reloj).ejecutar(OTRO_USUARIO, ID, 1, datos())


def test_eliminar() -> None:
    repositorio, _ = preparar()

    EliminarPlantilla(repositorio).ejecutar(USUARIO, ID, 1)

    assert repositorio.items == {}


def test_eliminar_con_una_version_vieja() -> None:
    repositorio, _ = preparar()

    with pytest.raises(VersionDistinta):
        EliminarPlantilla(repositorio).ejecutar(USUARIO, ID, 2)

    assert (USUARIO, ID) in repositorio.items
