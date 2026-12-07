"""Casos de uso de la proyección y la comparativa, y el parámetro `hoy` (ADR 0021)."""

from datetime import UTC, date, datetime

import pytest

from compartido.mes import Mes
from compartido.peticion_http import PeticionInvalida
from contextos.informes.aplicacion.obtener_comparativa import ObtenerComparativa
from contextos.informes.aplicacion.obtener_proyeccion import ObtenerProyeccion
from contextos.informes.aplicacion.repositorio_resumenes import ResumenGuardado
from contextos.informes.dominio.movimiento import TipoMovimiento
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.entrada.peticion import hoy_de_query
from tests.unit.informes.falsos import (
    AHORA,
    OTRO_USUARIO,
    USUARIO,
    CopiasEnMemoria,
    ResumenesEnMemoria,
    movimiento,
)

HOY = date(2026, 12, 10)


class RecurrentesFijos:
    def __init__(self, importe: int) -> None:
        self.importe = importe
        self.pedidos: list[tuple[str, Mes]] = []

    def del_mes(self, usuario_id: str, mes: Mes) -> int:
        self.pedidos.append((usuario_id, mes))
        return self.importe


# --- ObtenerProyeccion ----------------------------------------------------------------------


def test_la_proyeccion_usa_las_copias_del_mes_de_hoy_y_solo_las_de_la_persona() -> None:
    copias = CopiasEnMemoria()
    copias.guardar(
        USUARIO,
        movimiento(
            "n",
            fecha=date(2026, 12, 1),
            tipo=TipoMovimiento.INGRESO,
            categoria="NOMINA",
            importe_centimos=220000,
        ),
        AHORA,
    )
    copias.guardar(USUARIO, movimiento("c", fecha=date(2026, 12, 5), importe_centimos=1000), AHORA)
    copias.guardar(USUARIO, movimiento("nov", fecha=date(2026, 11, 30)), AHORA)  # otro mes
    copias.guardar(OTRO_USUARIO, movimiento("ajeno", fecha=date(2026, 12, 5)), AHORA)
    recurrentes = RecurrentesFijos(0)

    proyeccion = ObtenerProyeccion(copias, recurrentes).ejecutar(USUARIO, HOY)

    assert proyeccion.ingresos == 220000
    assert proyeccion.variables_hasta_hoy == 1000
    assert proyeccion.proyeccion_gastos == 3100  # 1000 × 31 ÷ 10
    assert recurrentes.pedidos == [(USUARIO, Mes(2026, 12))]


def test_la_proyeccion_incluye_los_recurrentes_pendientes_del_puerto() -> None:
    proyeccion = ObtenerProyeccion(CopiasEnMemoria(), RecurrentesFijos(5000)).ejecutar(USUARIO, HOY)

    assert proyeccion.recurrentes_pendientes == 5000
    assert proyeccion.proyeccion_gastos == 5000


# --- ObtenerComparativa ---------------------------------------------------------------------


def guardar(resumenes: ResumenesEnMemoria, mes: Mes, importe: int, usuario: str = USUARIO) -> None:
    resumen = ResumenMensual.calcular(
        mes, [movimiento(importe_centimos=importe, fecha=date(mes.anio, mes.numero, 1))]
    )
    resumenes.guardar(usuario, ResumenGuardado(resumen, 1, AHORA, AHORA), None)


def test_la_comparativa_lee_el_mes_y_los_tres_anteriores_de_la_persona() -> None:
    resumenes = ResumenesEnMemoria()
    guardar(resumenes, Mes(2026, 8), 99999)  # fuera del rango
    guardar(resumenes, Mes(2026, 10), 4000)
    guardar(resumenes, Mes(2026, 11), 6000)
    guardar(resumenes, Mes(2026, 12), 4500)
    guardar(resumenes, Mes(2026, 11), 77777, usuario=OTRO_USUARIO)

    comparativa = ObtenerComparativa(resumenes).ejecutar(USUARIO, Mes(2026, 12))

    assert comparativa.meses_en_la_media == 2
    assert (comparativa.gastos.actual, comparativa.gastos.anterior, comparativa.gastos.media) == (
        4500,
        6000,
        5000,
    )


# --- El parámetro hoy (B2) ------------------------------------------------------------------

AHORA_UTC = datetime(2026, 12, 10, 23, 30, tzinfo=UTC)


@pytest.mark.parametrize("texto", ["2026-12-09", "2026-12-10", "2026-12-11"])
def test_hoy_acepta_el_dia_utc_y_uno_a_cada_lado(texto: str) -> None:
    assert hoy_de_query(texto, AHORA_UTC) == date.fromisoformat(texto)


@pytest.mark.parametrize("texto", ["2026-12-08", "2026-12-12", "2025-12-10"])
def test_hoy_rechaza_una_fecha_mas_lejana(texto: str) -> None:
    with pytest.raises(PeticionInvalida) as error:
        hoy_de_query(texto, AHORA_UTC)

    assert error.value.errores[0][0] == "hoy"


@pytest.mark.parametrize(
    "texto", [None, "", "20261210", "2026-12-10T00:00", "2026-13-01", "2026-02-30", " 2026-12-10"]
)
def test_hoy_rechaza_lo_que_no_es_una_fecha_aaaa_mm_dd(texto: str | None) -> None:
    """`date.fromisoformat` acepta también `20261210`: aquí solo vale AAAA-MM-DD."""
    with pytest.raises(PeticionInvalida):
        hoy_de_query(texto, AHORA_UTC)


def test_el_dia_utc_sale_del_instante_aunque_venga_en_otra_zona() -> None:
    from datetime import timedelta, timezone

    # 01:00 del 11 en UTC+2 son las 23:00 del 10 en UTC.
    madrugada = datetime(2026, 12, 11, 1, 0, tzinfo=timezone(timedelta(hours=2)))

    assert hoy_de_query("2026-12-09", madrugada) == date(2026, 12, 9)
    with pytest.raises(PeticionInvalida):
        hoy_de_query("2026-12-12", madrugada)
