"""`Exportacion`: estados, transiciones y estados calculados al leer (plan 3.4 y 12.1; ADR 0036).

Interfaz que fijan estos tests:
- `contextos.portabilidad.dominio.exportacion`: `Exportacion` (dataclass inmutable) y `Estado`
  (`StrEnum`: PREPARANDO, LISTA, FALLIDA, CADUCADA).
- `Exportacion.nueva(id_, ahora)`: PREPARANDO, `creada_en = ahora`, `partes_esperadas` = las 4.
- `.marcar_lista(ahora, recuento, tamano_bytes)` y `.marcar_fallida(motivo)`: solo desde PREPARANDO,
  si no lanzan `TransicionNoValida` (de `dominio.errores`).
- `.visible_en(ahora)`: la que se muestra (calculada al leer, nunca se guarda).
- `contextos.portabilidad.dominio.recuento.Recuento(transacciones, plantillas, presupuestos,
  recurrentes)`.
"""

from datetime import timedelta
from typing import Any

import pytest

from tests.unit.portabilidad.fabricas import AHORA, ID, PARTES, dominio


def nueva() -> Any:
    return dominio("exportacion").Exportacion.nueva(ID, AHORA)


def lista(exportacion: Any, ahora: Any = AHORA) -> Any:
    recuento = dominio("recuento").Recuento(312, 6, 4, 5)
    return exportacion.marcar_lista(ahora, recuento, 20480)


def estado() -> Any:
    return dominio("exportacion").Estado


def test_una_exportacion_nueva_esta_preparando_y_espera_las_cuatro_partes() -> None:
    exportacion = nueva()

    assert exportacion.estado is estado().PREPARANDO
    assert exportacion.creada_en == AHORA
    assert tuple(exportacion.partes_esperadas) == PARTES
    assert exportacion.lista_en is None
    assert exportacion.recuento is None
    assert exportacion.tamano_bytes is None
    assert exportacion.motivo_fallo is None


def test_pasa_a_lista_con_su_recuento_y_su_tamano() -> None:
    marcada = lista(nueva(), AHORA + timedelta(seconds=5))

    assert marcada.estado is estado().LISTA
    assert marcada.lista_en == AHORA + timedelta(seconds=5)
    assert marcada.recuento.transacciones == 312
    assert marcada.tamano_bytes == 20480


def test_pasa_a_fallida_con_su_motivo() -> None:
    fallida = nueva().marcar_fallida("parte-no-valida")

    assert fallida.estado is estado().FALLIDA
    assert fallida.motivo_fallo == "parte-no-valida"


def test_solo_se_sale_de_preparando() -> None:
    transicion_no_valida = dominio("errores").TransicionNoValida
    original = nueva()

    for terminal in (lista(original), original.marcar_fallida("x")):
        with pytest.raises(transicion_no_valida):
            lista(terminal)
        with pytest.raises(transicion_no_valida):
            terminal.marcar_fallida("otra")


def test_a_los_15_minutos_exactos_se_muestra_fallida_y_a_los_14_59_sigue_preparando() -> None:
    original = nueva()

    assert original.visible_en(AHORA + timedelta(minutes=14, seconds=59)).estado is (
        estado().PREPARANDO
    )
    assert original.visible_en(AHORA + timedelta(minutes=15)).estado is estado().FALLIDA


def test_lo_calculado_al_leer_no_modifica_la_original() -> None:
    original = nueva()

    original.visible_en(AHORA + timedelta(hours=2))

    assert original.estado is estado().PREPARANDO


def test_una_lista_real_gana_aunque_haya_pasado_el_plazo_de_preparacion() -> None:
    """Si la montadora termina tarde, gana el estado real (precedente: ADR 0020 y 0024)."""
    tarde = lista(nueva(), AHORA + timedelta(minutes=20))

    assert tarde.visible_en(AHORA + timedelta(minutes=21)).estado is estado().LISTA


def test_a_las_24_horas_de_estar_lista_se_muestra_caducada() -> None:
    marcada = lista(nueva())

    assert marcada.visible_en(AHORA + timedelta(hours=23, minutes=59)).estado is estado().LISTA
    assert marcada.visible_en(AHORA + timedelta(hours=24)).estado is estado().CADUCADA


def test_una_fallida_sigue_fallida_con_el_tiempo() -> None:
    fallida = nueva().marcar_fallida("parte-no-valida")

    assert fallida.visible_en(AHORA + timedelta(days=3)).estado is estado().FALLIDA
