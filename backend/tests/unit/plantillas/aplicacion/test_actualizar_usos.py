"""Caso de uso: marcar el uso de una plantilla y recalcular su contador (ADR 0018).

Los eventos pueden llegar repetidos o desordenados: el resultado debe ser el mismo.
"""

from datetime import UTC, datetime, timedelta

import pytest

from contextos.plantillas.aplicacion.actualizar_usos_de_plantilla import (
    ActualizarUsosDePlantilla,
    DemasiadosConflictos,
    UsoEliminado,
    UsoRegistrado,
)
from contextos.plantillas.aplicacion.repositorio_usos import ConteoGuardado
from contextos.plantillas.dominio.uso import UsoDePlantilla
from tests.unit.plantillas.usos_en_memoria import UsosEnMemoria

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
OTRA_PLANTILLA = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
AHORA = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)


def uso(tx: str = "tx-1", version: int = 1, plantilla: str = PLANTILLA) -> UsoDePlantilla:
    return UsoDePlantilla(id_plantilla=plantilla, id_transaccion=tx, version_tx=version)


@pytest.fixture
def usos() -> UsosEnMemoria:
    return UsosEnMemoria()


@pytest.fixture
def actualizar(usos: UsosEnMemoria) -> ActualizarUsosDePlantilla:
    return ActualizarUsosDePlantilla(usos, lambda: AHORA)


def conteo(usos: UsosEnMemoria, plantilla: str = PLANTILLA, usuario: str = USUARIO) -> int | None:
    guardado = usos.obtener_conteo(usuario, plantilla)
    return None if guardado is None else guardado.usos


def test_registrar_dos_usos_cuenta_dos(
    usos: UsosEnMemoria, actualizar: ActualizarUsosDePlantilla
) -> None:
    actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-1")))
    actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-2")))

    assert conteo(usos) == 2
    guardado = usos.obtener_conteo(USUARIO, PLANTILLA)
    assert guardado is not None and guardado.version == 2


def test_borrar_un_uso_lo_descuenta(
    usos: UsosEnMemoria, actualizar: ActualizarUsosDePlantilla
) -> None:
    actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-1")))
    actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-2")))

    actualizar.ejecutar(USUARIO, UsoEliminado(uso("tx-1", version=1)))

    assert conteo(usos) == 1


def test_un_evento_repetido_no_cuenta_dos_veces_ni_reescribe(
    usos: UsosEnMemoria, actualizar: ActualizarUsosDePlantilla
) -> None:
    assert actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-1"))) is True

    assert actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-1"))) is False
    assert conteo(usos) == 1
    guardado = usos.obtener_conteo(USUARIO, PLANTILLA)
    assert guardado is not None and guardado.version == 1


def test_la_lapida_que_llega_antes_que_el_alta_gana(
    usos: UsosEnMemoria, actualizar: ActualizarUsosDePlantilla
) -> None:
    """Mover una transacción emite Eliminada(v) y Registrada(v + 1); aquí, el borrado de v
    llega antes que el alta atrasada de esa misma versión: no la resucita."""
    actualizar.ejecutar(USUARIO, UsoEliminado(uso("tx-1", version=1)))
    actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-1", version=1)))

    assert conteo(usos) == 0


def test_un_alta_de_una_version_mayor_si_revive_la_marca(
    usos: UsosEnMemoria, actualizar: ActualizarUsosDePlantilla
) -> None:
    """Cambio de fecha: Eliminada(v1) y Registrada(v2) del mismo id, en cualquier orden."""
    actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-1", version=2)))
    actualizar.ejecutar(USUARIO, UsoEliminado(uso("tx-1", version=1)))

    assert conteo(usos) == 1


def test_sin_marcas_vivas_el_contador_queda_en_cero(
    usos: UsosEnMemoria, actualizar: ActualizarUsosDePlantilla
) -> None:
    actualizar.ejecutar(USUARIO, UsoEliminado(uso("tx-1")))

    assert conteo(usos) == 0


def test_cada_plantilla_y_cada_persona_tienen_su_contador(
    usos: UsosEnMemoria, actualizar: ActualizarUsosDePlantilla
) -> None:
    actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-1")))
    actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-2", plantilla=OTRA_PLANTILLA)))
    actualizar.ejecutar(OTRO_USUARIO, UsoRegistrado(uso("tx-3")))

    assert conteo(usos) == 1
    assert conteo(usos, OTRA_PLANTILLA) == 1
    assert conteo(usos, usuario=OTRO_USUARIO) == 1


def test_la_lapida_caduca_a_los_30_dias(actualizar: ActualizarUsosDePlantilla) -> None:
    registro: list[datetime] = []

    class Espia(UsosEnMemoria):
        def marcar_eliminado(
            self, usuario_id: str, uso: UsoDePlantilla, ahora: datetime, expira_en: datetime
        ) -> None:
            registro.append(expira_en)
            super().marcar_eliminado(usuario_id, uso, ahora, expira_en)

    ActualizarUsosDePlantilla(Espia(), lambda: AHORA).ejecutar(USUARIO, UsoEliminado(uso()))

    assert registro == [AHORA + timedelta(days=30)]


def test_si_otro_recalculo_escribe_entre_medias_se_reintenta(usos: UsosEnMemoria) -> None:
    actualizar = ActualizarUsosDePlantilla(usos, lambda: AHORA)
    # Otro recálculo guarda un contador (versión 1) justo antes de nuestra escritura.
    usos.antes_de_guardar_conteo.append(ConteoGuardado(usos=0, version=1))

    actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-1")))

    guardado = usos.obtener_conteo(USUARIO, PLANTILLA)
    assert guardado == ConteoGuardado(usos=1, version=2)


def test_si_cambia_en_todos_los_intentos_falla_para_que_se_reintente_el_evento(
    usos: UsosEnMemoria,
) -> None:
    actualizar = ActualizarUsosDePlantilla(usos, lambda: AHORA, intentos=2)
    usos.antes_de_guardar_conteo.extend(
        [ConteoGuardado(usos=0, version=1), ConteoGuardado(usos=0, version=2)]
    )

    with pytest.raises(DemasiadosConflictos):
        actualizar.ejecutar(USUARIO, UsoRegistrado(uso("tx-1")))
