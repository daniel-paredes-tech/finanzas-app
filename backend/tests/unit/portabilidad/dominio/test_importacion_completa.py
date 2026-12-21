"""`ImportacionCompleta`: transiciones y estados calculados (plan 3.4 y 12.1; ADR 0036).

Interfaz que fijan estos tests:
- `dominio.importacion_completa`: `ImportacionCompleta` (dataclass inmutable) y `Estado`
  (ESPERANDO_ARCHIVO, VALIDANDO, BORRADOR, RECHAZADA, CADUCADA, CONFIRMADA, COMPLETADA, INCOMPLETA).
- `ImportacionCompleta.nueva(id_, ahora)` -> ESPERANDO_ARCHIVO con `creada_en`.
- `.validando()`, `.a_borrador(resumen, ahora)` (guarda `validada_en = ahora`), `.rechazar(motivo)`,
  `.confirmar(ahora)`, `.con_resultado(contexto, resultado)` (el primero gana), `.completar()`.
  Una transición que no toca lanza `TransicionNoValida` (de `dominio.errores`); confirmar fuera de
  plazo lanza `ImportacionNoConfirmable` (de `dominio.errores`).
- `.visible_en(ahora)`: calculada al leer. `.confirmable_hasta` = `validada_en + 12 h` o None.
- `dominio.resumen.Resumen(format_version, exportado_en, recuento, primera_fecha, ultima_fecha)`.
- `dominio.resultados`: `ResultadoDeParte(nuevas, ya_existian, no_importadas, motivos=())` y
  `ResultadoDeTransacciones(pedidas, ya_pedidas)`.
"""

from datetime import date, timedelta
from typing import Any

import pytest

from tests.unit.portabilidad.fabricas import AHORA, ID, PARTES, dominio

EXPORTADO = AHORA - timedelta(hours=1)


def modulo_() -> Any:
    return dominio("importacion_completa")


def estado() -> Any:
    return modulo_().Estado


def resumen() -> Any:
    recuento = dominio("recuento").Recuento(312, 6, 4, 5)
    return dominio("resumen").Resumen(1, EXPORTADO, recuento, date(2026, 10, 1), date(2026, 12, 19))


def parte(nuevas: int = 1) -> Any:
    return dominio("resultados").ResultadoDeParte(nuevas, 0, 0, ())


def transacciones() -> Any:
    return dominio("resultados").ResultadoDeTransacciones(10, 2)


def nueva() -> Any:
    return modulo_().ImportacionCompleta.nueva(ID, AHORA)


def borrador(validada_en: Any = AHORA) -> Any:
    return nueva().validando().a_borrador(resumen(), validada_en)


def confirmada(en: Any = AHORA) -> Any:
    return borrador(en).confirmar(en)


def con_resultados(importacion: Any, contextos: tuple[str, ...]) -> Any:
    for contexto in contextos:
        resultado = transacciones() if contexto == "transacciones" else parte()
        importacion = importacion.con_resultado(contexto, resultado)
    return importacion


def test_nueva_espera_el_archivo() -> None:
    assert nueva().estado is estado().ESPERANDO_ARCHIVO
    assert nueva().creada_en == AHORA


def test_el_camino_feliz_hasta_completada() -> None:
    final = con_resultados(confirmada(), PARTES).completar()

    assert final.estado is estado().COMPLETADA


def test_una_validacion_puede_acabar_en_rechazada_con_motivo() -> None:
    rechazada = nueva().validando().rechazar("estructura-no-valida")

    assert rechazada.estado is estado().RECHAZADA
    assert rechazada.motivo_rechazo == "estructura-no-valida"


@pytest.mark.parametrize(
    "origen",
    [
        lambda: nueva().rechazar("x"),  # sin validar no hay borrador
        lambda: borrador().validando(),
        lambda: nueva().a_borrador(resumen(), AHORA),  # sin pasar por VALIDANDO
        lambda: nueva().confirmar(AHORA),
        lambda: nueva().validando().confirmar(AHORA),
        lambda: nueva().validando().rechazar("x").confirmar(AHORA),
        lambda: confirmada().confirmar(AHORA),
        lambda: nueva().completar(),
        lambda: borrador().completar(),
    ],
)
def test_las_transiciones_que_no_tocan_se_rechazan(origen: Any) -> None:
    with pytest.raises(dominio("errores").TransicionNoValida):
        origen()


def test_confirmar_vale_hasta_11_59_59_y_a_las_12_00_00_ya_no() -> None:
    validada = borrador(AHORA)

    assert validada.confirmar(AHORA + timedelta(hours=11, minutes=59, seconds=59)).estado is (
        estado().CONFIRMADA
    )
    with pytest.raises(dominio("errores").ImportacionNoConfirmable):
        validada.confirmar(AHORA + timedelta(hours=12))


def test_el_borrador_sabe_hasta_cuando_se_puede_confirmar() -> None:
    assert borrador(AHORA).confirmable_hasta == AHORA + timedelta(hours=12)
    assert nueva().confirmable_hasta is None


def test_sin_archivo_o_sin_validar_a_los_30_minutos_se_muestra_rechazada() -> None:
    for original in (nueva(), nueva().validando()):
        assert original.visible_en(AHORA + timedelta(minutes=29, seconds=59)).estado is (
            original.estado
        )
        visible = original.visible_en(AHORA + timedelta(minutes=30))
        assert visible.estado is estado().RECHAZADA
        assert visible.motivo_rechazo  # un texto fijo, sin datos


def test_un_borrador_pasadas_las_12_horas_se_muestra_caducada() -> None:
    validada = borrador(AHORA)

    assert validada.visible_en(AHORA + timedelta(hours=11, minutes=59)).estado is estado().BORRADOR
    assert validada.visible_en(AHORA + timedelta(hours=12)).estado is estado().CADUCADA


def test_confirmada_con_3_de_4_resultados_a_los_60_minutos_es_incompleta() -> None:
    parcial = con_resultados(confirmada(), PARTES[:3])

    assert parcial.visible_en(AHORA + timedelta(minutes=59)).estado is estado().CONFIRMADA
    assert parcial.visible_en(AHORA + timedelta(minutes=60)).estado is estado().INCOMPLETA


def test_con_los_4_resultados_es_completada_aunque_haya_pasado_el_plazo() -> None:
    todos = con_resultados(confirmada(), PARTES)

    assert todos.visible_en(AHORA + timedelta(hours=3)).estado is estado().COMPLETADA


def test_el_primer_resultado_de_cada_parte_gana() -> None:
    primero = confirmada().con_resultado("plantillas", parte(nuevas=3))

    despues = primero.con_resultado("plantillas", parte(nuevas=9))

    assert despues.resultados["plantillas"].nuevas == 3


def test_solo_hay_resultados_de_las_cuatro_partes() -> None:
    with pytest.raises(ValueError):
        confirmada().con_resultado("tickets", parte())


def test_completa_solo_con_las_cuatro() -> None:
    assert not con_resultados(confirmada(), PARTES[:3]).completa
    assert con_resultados(confirmada(), PARTES).completa
