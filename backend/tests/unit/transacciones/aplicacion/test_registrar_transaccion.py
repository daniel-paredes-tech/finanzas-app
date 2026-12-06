"""Tests de RegistrarTransaccion."""

import pytest

from contextos.transacciones.aplicacion.registrar_transaccion import RegistrarTransaccion
from contextos.transacciones.dominio.errores import TransaccionInvalida, TransaccionYaExiste
from contextos.transacciones.dominio.origen import Origen
from tests.unit.transacciones.aplicacion.fabricas import (
    ID,
    INICIO,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
)
from tests.unit.transacciones.repositorio_en_memoria import RepositorioEnMemoria


def test_registra_la_version_1_manual_con_la_hora_del_reloj() -> None:
    repositorio = RepositorioEnMemoria()

    transaccion = RegistrarTransaccion(repositorio, RelojFalso()).ejecutar(USUARIO, ID, datos())

    assert transaccion.id == ID
    assert transaccion.version == 1
    assert transaccion.origen is Origen.MANUAL
    assert transaccion.creado_en == transaccion.actualizado_en == INICIO
    assert repositorio.obtener(USUARIO, transaccion.fecha, ID) == transaccion


def test_registrar_dos_veces_el_mismo_id_no_duplica() -> None:
    repositorio = RepositorioEnMemoria()
    registrar = RegistrarTransaccion(repositorio, RelojFalso())
    registrar.ejecutar(USUARIO, ID, datos())

    with pytest.raises(TransaccionYaExiste):
        registrar.ejecutar(USUARIO, ID, datos())

    assert len(repositorio.items) == 1


def test_el_mismo_id_en_otro_usuario_es_otra_transaccion() -> None:
    repositorio = RepositorioEnMemoria()
    registrar = RegistrarTransaccion(repositorio, RelojFalso())

    registrar.ejecutar(USUARIO, ID, datos())
    registrar.ejecutar(OTRO_USUARIO, ID, datos())

    assert len(repositorio.items) == 2


def test_un_id_invalido_no_llega_al_repositorio() -> None:
    repositorio = RepositorioEnMemoria()

    with pytest.raises(TransaccionInvalida):
        RegistrarTransaccion(repositorio, RelojFalso()).ejecutar(USUARIO, "no-es-uuid", datos())

    assert repositorio.escrituras == 0


def test_registra_desde_una_plantilla() -> None:
    repositorio = RepositorioEnMemoria()
    plantilla = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"

    transaccion = RegistrarTransaccion(repositorio, RelojFalso()).ejecutar(
        USUARIO, ID, datos(), origen=Origen.PLANTILLA, origen_id=plantilla
    )

    assert (transaccion.origen, transaccion.origen_id) == (Origen.PLANTILLA, plantilla)
    assert repositorio.obtener(USUARIO, transaccion.fecha, ID) == transaccion
