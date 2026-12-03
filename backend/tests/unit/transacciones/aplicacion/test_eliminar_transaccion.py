"""Tests de EliminarTransaccion."""

from datetime import date

import pytest

from contextos.transacciones.aplicacion.editar_transaccion import EditarTransaccion
from contextos.transacciones.aplicacion.eliminar_transaccion import EliminarTransaccion
from contextos.transacciones.aplicacion.registrar_transaccion import RegistrarTransaccion
from contextos.transacciones.dominio.errores import TransaccionNoEncontrada, VersionDistinta
from tests.unit.transacciones.aplicacion.fabricas import ID, USUARIO, RelojFalso, datos
from tests.unit.transacciones.repositorio_en_memoria import RepositorioEnMemoria

DIA = date(2026, 12, 3)


def preparar() -> RepositorioEnMemoria:
    repositorio = RepositorioEnMemoria()
    RegistrarTransaccion(repositorio, RelojFalso()).ejecutar(USUARIO, ID, datos())
    return repositorio


def test_elimina_con_la_version_actual() -> None:
    repositorio = preparar()

    EliminarTransaccion(repositorio).ejecutar(USUARIO, DIA, ID, 1)

    assert repositorio.items == {}


def test_con_una_version_vieja_no_elimina() -> None:
    repositorio = preparar()
    EditarTransaccion(repositorio, RelojFalso()).ejecutar(USUARIO, DIA, ID, 1, datos(nota="x"))

    with pytest.raises(VersionDistinta):
        EliminarTransaccion(repositorio).ejecutar(USUARIO, DIA, ID, 1)

    assert len(repositorio.items) == 1


def test_eliminar_dos_veces_da_no_encontrada() -> None:
    repositorio = preparar()
    EliminarTransaccion(repositorio).ejecutar(USUARIO, DIA, ID, 1)

    with pytest.raises(TransaccionNoEncontrada):
        EliminarTransaccion(repositorio).ejecutar(USUARIO, DIA, ID, 1)
