"""Tests de EditarTransaccion: bloqueo optimista y cambio de fecha (ADR 0002)."""

from datetime import date, timedelta

import pytest

from contextos.transacciones.aplicacion.editar_transaccion import EditarTransaccion
from contextos.transacciones.aplicacion.registrar_transaccion import RegistrarTransaccion
from contextos.transacciones.dominio.errores import (
    TransaccionNoEncontrada,
    TransaccionYaExiste,
    VersionDistinta,
)
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.transaccion import Transaccion
from tests.unit.transacciones.aplicacion.fabricas import (
    ID,
    INICIO,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
)
from tests.unit.transacciones.repositorio_en_memoria import RepositorioEnMemoria

DIA = date(2026, 12, 3)


def preparar() -> tuple[RepositorioEnMemoria, EditarTransaccion, Transaccion]:
    repositorio = RepositorioEnMemoria()
    reloj = RelojFalso()
    registrada = RegistrarTransaccion(repositorio, reloj).ejecutar(USUARIO, ID, datos())
    return repositorio, EditarTransaccion(repositorio, reloj), registrada


def test_edita_sube_la_version_y_guarda() -> None:
    repositorio, editar, registrada = preparar()

    editada = editar.ejecutar(USUARIO, DIA, ID, 1, datos(metodo_pago="BIZUM"))

    assert editada.version == 2
    assert editada.datos.metodo_pago is MetodoPago.BIZUM
    assert editada.creado_en == registrada.creado_en == INICIO
    assert editada.actualizado_en == INICIO + timedelta(minutes=1)
    assert repositorio.obtener(USUARIO, DIA, ID) == editada


def test_una_version_vieja_da_version_distinta_sin_escribir() -> None:
    repositorio, editar, _ = preparar()
    editar.ejecutar(USUARIO, DIA, ID, 1, datos(metodo_pago="BIZUM"))  # ahora va por la 2
    escrituras = repositorio.escrituras

    with pytest.raises(VersionDistinta):
        editar.ejecutar(USUARIO, DIA, ID, 1, datos(metodo_pago="EFECTIVO"))

    assert repositorio.escrituras == escrituras
    actual = repositorio.obtener(USUARIO, DIA, ID)
    assert actual is not None
    assert actual.datos.metodo_pago is MetodoPago.BIZUM


@pytest.mark.parametrize(
    ("usuario", "fecha"),
    [(USUARIO, date(2026, 12, 4)), (OTRO_USUARIO, DIA)],
)
def test_no_encontrada(usuario: str, fecha: date) -> None:
    _, editar, _ = preparar()

    with pytest.raises(TransaccionNoEncontrada):
        editar.ejecutar(usuario, fecha, ID, 1, datos())


def test_cambiar_la_fecha_mueve_la_transaccion_sin_duplicarla() -> None:
    repositorio, editar, _ = preparar()

    editada = editar.ejecutar(USUARIO, DIA, ID, 1, datos(fecha="2026-11-28"))

    assert editada.fecha == date(2026, 11, 28)
    assert editada.id == ID
    assert editada.version == 2
    assert repositorio.obtener(USUARIO, DIA, ID) is None
    assert repositorio.obtener(USUARIO, date(2026, 11, 28), ID) == editada
    assert len(repositorio.items) == 1


class RepositorioConCarrera(RepositorioEnMemoria):
    """Otro dispositivo guarda una edición justo después de que el caso de uso lea."""

    def obtener(self, usuario_id: str, fecha: date, id_: str) -> Transaccion | None:
        leida = super().obtener(usuario_id, fecha, id_)
        if leida is not None and leida.version == 1:
            otra = leida.editar(datos(nota="Del otro dispositivo"), leida.actualizado_en)
            super().guardar_edicion(usuario_id, fecha, otra, 1)
        return leida


def test_si_otra_edicion_gana_la_carrera_el_repositorio_lo_detecta() -> None:
    # El caso de uso lee la versión 1 (coincide con If-Match), pero cuando escribe ya hay
    # una 2: la escritura condicional lo detecta y nadie pisa a nadie.
    repositorio = RepositorioConCarrera()
    reloj = RelojFalso()
    RegistrarTransaccion(repositorio, reloj).ejecutar(USUARIO, ID, datos())

    with pytest.raises(VersionDistinta):
        EditarTransaccion(repositorio, reloj).ejecutar(
            USUARIO, DIA, ID, 1, datos(metodo_pago="EFECTIVO")
        )

    guardada = RepositorioEnMemoria.obtener(repositorio, USUARIO, DIA, ID)
    assert guardada is not None
    assert guardada.datos.nota == "Del otro dispositivo"


def test_mover_a_una_ruta_ocupada_da_ya_existe() -> None:
    repositorio, editar, registrada = preparar()
    # Caso raro: ya hay algo con el mismo id en la fecha de destino.
    repositorio.items[(USUARIO, date(2026, 11, 28), ID)] = registrada

    with pytest.raises(TransaccionYaExiste):
        editar.ejecutar(USUARIO, DIA, ID, 1, datos(fecha="2026-11-28"))
