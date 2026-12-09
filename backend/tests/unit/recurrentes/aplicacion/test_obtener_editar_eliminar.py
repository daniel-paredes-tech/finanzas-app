"""Tests de ObtenerRecurrente, EditarRecurrente y EliminarRecurrente (bloqueo optimista)."""

from datetime import timedelta

import pytest

from contextos.recurrentes.aplicacion.crear_recurrente import CrearRecurrente
from contextos.recurrentes.aplicacion.editar_recurrente import EditarRecurrente
from contextos.recurrentes.aplicacion.eliminar_recurrente import EliminarRecurrente
from contextos.recurrentes.aplicacion.obtener_recurrente import ObtenerRecurrente
from contextos.recurrentes.dominio.errores import RecurrenteNoEncontrado, VersionDistinta
from tests.unit.recurrentes.dobles import RecurrentesEnMemoria as RepositorioEnMemoria
from tests.unit.recurrentes.fabricas import (
    ID,
    INICIO,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
)


def preparar() -> tuple[RepositorioEnMemoria, RelojFalso]:
    repositorio = RepositorioEnMemoria()
    reloj = RelojFalso()
    CrearRecurrente(repositorio, reloj).ejecutar(USUARIO, ID, datos())
    return repositorio, reloj


def test_obtener() -> None:
    repositorio, _ = preparar()

    assert ObtenerRecurrente(repositorio).ejecutar(USUARIO, ID).id == ID


def test_la_de_otro_usuario_no_existe() -> None:
    repositorio, _ = preparar()

    with pytest.raises(RecurrenteNoEncontrado):
        ObtenerRecurrente(repositorio).ejecutar(OTRO_USUARIO, ID)


def test_editar_con_la_version_actual() -> None:
    repositorio, reloj = preparar()

    editada = EditarRecurrente(repositorio, reloj).ejecutar(USUARIO, ID, 1, datos(dia_del_mes=3))

    assert (editada.version, editada.datos.dia_del_mes) == (2, 3)
    assert editada.creado_en == INICIO
    assert editada.actualizado_en == INICIO + timedelta(minutes=1)
    assert repositorio.obtener(USUARIO, ID) == editada


def test_editar_con_una_version_vieja_no_escribe() -> None:
    repositorio, reloj = preparar()
    editar = EditarRecurrente(repositorio, reloj)
    editar.ejecutar(USUARIO, ID, 1, datos(dia_del_mes=3))
    escrituras = repositorio.escrituras

    with pytest.raises(VersionDistinta):
        editar.ejecutar(USUARIO, ID, 1, datos(dia_del_mes=7))

    assert repositorio.escrituras == escrituras
    assert repositorio.items[(USUARIO, ID)].datos.dia_del_mes == 3


def test_editar_lo_que_no_existe() -> None:
    repositorio, reloj = preparar()

    with pytest.raises(RecurrenteNoEncontrado):
        EditarRecurrente(repositorio, reloj).ejecutar(OTRO_USUARIO, ID, 1, datos())


def test_eliminar() -> None:
    repositorio, _ = preparar()

    EliminarRecurrente(repositorio).ejecutar(USUARIO, ID, 1)

    assert repositorio.items == {}


def test_eliminar_con_una_version_vieja() -> None:
    repositorio, _ = preparar()

    with pytest.raises(VersionDistinta):
        EliminarRecurrente(repositorio).ejecutar(USUARIO, ID, 2)

    assert (USUARIO, ID) in repositorio.items
