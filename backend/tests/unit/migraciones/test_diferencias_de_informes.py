"""Qué sobra en informes frente a transacciones (reconciliación, mantenimiento 02)."""

from datetime import date

from compartido.mes import Mes
from contextos.informes.aplicacion.cambio_de_transaccion import Registrada, TransaccionRecibida
from contextos.informes.aplicacion.repositorio_indice_etiquetas import EntradaDeEtiqueta
from contextos.informes.dominio.movimiento import Movimiento, TipoMovimiento
from migraciones.reconciliar_informes.diferencias import (
    CopiaViva,
    EntradaViva,
    TransaccionViva,
    calcular,
)
from tests.unit.informes.falsos import movimiento

ANA, BEA = "ana", "bea"


def tx(usuario: str, m: Movimiento, *etiquetas: str) -> TransaccionViva:
    return TransaccionViva(usuario, Registrada(TransaccionRecibida(m, tuple(etiquetas))))


def entrada(m: Movimiento, etiqueta: str) -> EntradaDeEtiqueta:
    return EntradaDeEtiqueta(
        etiqueta=etiqueta,
        fecha=m.fecha,
        id=m.id,
        version=m.version,
        tipo=TipoMovimiento.GASTO,
        importe_centimos=m.importe_centimos,
    )


def test_todo_al_dia_no_sobra_ni_falta_nada() -> None:
    m = movimiento("a")
    d = calcular(
        [CopiaViva(ANA, m)], [EntradaViva(ANA, entrada(m, "viaje"))], [tx(ANA, m, "viaje")]
    )

    assert d.copias_sobrantes == () and d.entradas_sobrantes == ()
    assert d.copias_pendientes == 0
    assert d.meses == ((ANA, Mes(2026, 12)),)


def test_sobra_la_copia_y_la_etiqueta_de_una_transaccion_borrada() -> None:
    m = movimiento("a")
    copia, ent = CopiaViva(ANA, m), EntradaViva(ANA, entrada(m, "viaje"))

    d = calcular([copia], [ent], [])

    assert d.copias_sobrantes == (copia,)
    assert d.entradas_sobrantes == (ent,)
    assert d.meses == ((ANA, Mes(2026, 12)),)  # el mes se recalcula y queda vacío


def test_una_transaccion_de_otra_persona_con_el_mismo_id_no_respalda_la_copia() -> None:
    m = movimiento("a")
    copia = CopiaViva(ANA, m)

    d = calcular([copia], [], [tx(BEA, m)])

    assert d.copias_sobrantes == (copia,)


def test_un_cambio_de_mes_perdido_deja_sobrante_la_copia_vieja_y_pendiente_la_nueva() -> None:
    vieja = movimiento("a", fecha=date(2026, 11, 30))
    nueva = movimiento("a", fecha=date(2026, 12, 1), version=2)
    copia = CopiaViva(ANA, vieja)

    d = calcular([copia], [], [tx(ANA, nueva)])

    assert d.copias_sobrantes == (copia,)
    assert d.copias_pendientes == 1
    assert d.meses == ((ANA, Mes(2026, 11)), (ANA, Mes(2026, 12)))


def test_un_cambio_de_dia_dentro_del_mes_no_deja_copia_sobrante_pero_si_etiqueta() -> None:
    vieja = movimiento("a", fecha=date(2026, 12, 3))
    nueva = movimiento("a", fecha=date(2026, 12, 9), version=2)
    ent = EntradaViva(ANA, entrada(vieja, "viaje"))

    d = calcular([CopiaViva(ANA, vieja)], [ent], [tx(ANA, nueva, "viaje")])

    assert d.copias_sobrantes == ()
    assert d.entradas_sobrantes == (ent,)
    assert d.copias_pendientes == 1


def test_sobra_la_entrada_de_una_etiqueta_quitada_y_no_la_que_sigue() -> None:
    m = movimiento("a")
    quitada, sigue = EntradaViva(ANA, entrada(m, "viaje")), EntradaViva(ANA, entrada(m, "casa"))

    d = calcular([CopiaViva(ANA, m)], [quitada, sigue], [tx(ANA, m, "casa")])

    assert d.entradas_sobrantes == (quitada,)


def test_una_transaccion_sin_copia_queda_pendiente() -> None:
    d = calcular([], [], [tx(ANA, movimiento("a"))])

    assert d.copias_pendientes == 1
    assert d.meses == ((ANA, Mes(2026, 12)),)


def test_una_copia_mas_nueva_que_la_transaccion_no_cuenta_como_pendiente() -> None:
    """Llegó un evento más nuevo que lo leído: la reescritura condicional no la pisaría."""
    d = calcular([CopiaViva(ANA, movimiento("a", version=3))], [], [tx(ANA, movimiento("a"))])

    assert d.copias_pendientes == 0 and d.copias_sobrantes == ()


def test_una_etiqueta_sin_entrada_en_el_indice_queda_pendiente() -> None:
    """El proyector de etiquetas es otra Lambda: pierde su evento y la copia sigue bien."""
    m = movimiento("a", version=2)
    vieja = EntradaViva(ANA, entrada(movimiento("a"), "casa"))

    d = calcular([CopiaViva(ANA, m)], [vieja], [tx(ANA, m, "casa", "viaje")])

    assert d.copias_pendientes == 0
    assert d.entradas_pendientes == 2  # "viaje" falta y "casa" es de una versión anterior


def test_un_mes_con_resumen_y_sin_copias_vivas_se_recalcula() -> None:
    """Todas sus copias son ya lápidas, pero el resumen puede seguir contando lo borrado."""
    d = calcular([], [], [], [(ANA, Mes(2026, 11))])

    assert d.meses == ((ANA, Mes(2026, 11)),)
