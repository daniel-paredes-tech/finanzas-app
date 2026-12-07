"""Tests de EliminarTransaccion."""

from datetime import date

import pytest

from contextos.transacciones.aplicacion.crear_transaccion_solicitada import (
    CrearTransaccionSolicitada,
)
from contextos.transacciones.aplicacion.editar_transaccion import EditarTransaccion
from contextos.transacciones.aplicacion.eliminar_transaccion import EliminarTransaccion
from contextos.transacciones.aplicacion.registrar_transaccion import RegistrarTransaccion
from contextos.transacciones.aplicacion.repositorio import ResultadoDeSolicitud
from contextos.transacciones.dominio.errores import TransaccionNoEncontrada, VersionDistinta
from contextos.transacciones.dominio.origen import Origen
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


# --- Guarda de los IDs pedidos (ADR 0020, E7) -----------------------------------------------

ID_IMPORTADO = "IMP-0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0"
IMPORTACION = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"


def test_borrar_una_transaccion_importada_no_deja_que_se_recree() -> None:
    repositorio = RepositorioEnMemoria()
    # Como en la realidad: una transacción con ID determinista solo llega por una solicitud.
    pedir = CrearTransaccionSolicitada(repositorio, RelojFalso())
    pedir.ejecutar(USUARIO, ID_IMPORTADO, datos(), Origen.IMPORTACION, IMPORTACION)

    EliminarTransaccion(repositorio).ejecutar(USUARIO, DIA, ID_IMPORTADO, 1)

    assert repositorio.items == {}
    resultado = pedir.ejecutar(USUARIO, ID_IMPORTADO, datos(), Origen.IMPORTACION, IMPORTACION)
    assert resultado is ResultadoDeSolicitud.YA_PEDIDA
    assert repositorio.items == {}
