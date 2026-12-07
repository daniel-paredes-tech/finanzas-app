"""Casos de uso de lectura de informes y parámetros de la API, con puertos falsos."""

from datetime import date

import pytest

from compartido.mes import Mes
from compartido.peticion_http import PeticionInvalida
from contextos.informes.aplicacion.obtener_evolucion import NumeroDeMesesInvalido, ObtenerEvolucion
from contextos.informes.aplicacion.obtener_resumen_del_mes import ObtenerResumenDelMes
from contextos.informes.aplicacion.repositorio_resumenes import ResumenGuardado
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.entrada.peticion import meses_de_query
from tests.unit.informes.falsos import (
    AHORA,
    DICIEMBRE,
    OTRO_USUARIO,
    USUARIO,
    ResumenesEnMemoria,
    movimiento,
)


def guardar(resumenes: ResumenesEnMemoria, mes: Mes, importe: int, usuario: str = USUARIO) -> None:
    resumen = ResumenMensual.calcular(
        mes, [movimiento(importe_centimos=importe, fecha=date(mes.anio, mes.numero, 1))]
    )
    resumenes.guardar(usuario, ResumenGuardado(resumen, 1, AHORA, AHORA), None)


def test_el_resumen_guardado() -> None:
    resumenes = ResumenesEnMemoria()
    guardar(resumenes, DICIEMBRE, 1250)

    vista = ObtenerResumenDelMes(resumenes).ejecutar(USUARIO, DICIEMBRE)

    assert vista.resumen.gastos == 1250
    assert vista.recalculado_en == AHORA


def test_un_mes_sin_resumen_es_cero_y_sin_fecha() -> None:
    vista = ObtenerResumenDelMes(ResumenesEnMemoria()).ejecutar(USUARIO, DICIEMBRE)

    assert vista.resumen == ResumenMensual(DICIEMBRE)
    assert vista.recalculado_en is None


def test_la_evolucion_rellena_los_meses_sin_datos_y_cruza_el_año() -> None:
    resumenes = ResumenesEnMemoria()
    guardar(resumenes, Mes(2026, 11), 100)
    guardar(resumenes, Mes(2027, 1), 300)
    guardar(resumenes, Mes(2026, 6), 999)  # fuera del rango
    guardar(resumenes, Mes(2026, 12), 555, usuario=OTRO_USUARIO)  # de otra persona

    meses = ObtenerEvolucion(resumenes).ejecutar(USUARIO, Mes(2027, 1), 4)

    assert [(str(r.mes), r.gastos) for r in meses] == [
        ("2026-10", 0),
        ("2026-11", 100),
        ("2026-12", 0),
        ("2027-01", 300),
    ]


@pytest.mark.parametrize("meses", [0, 25, -1])
def test_numero_de_meses_fuera_de_rango(meses: int) -> None:
    with pytest.raises(NumeroDeMesesInvalido):
        ObtenerEvolucion(ResumenesEnMemoria()).ejecutar(USUARIO, DICIEMBRE, meses)


@pytest.mark.parametrize(("texto", "esperado"), [(None, 6), ("1", 1), ("24", 24), ("12", 12)])
def test_meses_de_query(texto: str | None, esperado: int) -> None:
    assert meses_de_query(texto) == esperado


@pytest.mark.parametrize("texto", ["0", "25", "-3", "6.0", " 6", "+6", "٦", "", "seis"])
def test_meses_de_query_no_valido(texto: str) -> None:
    with pytest.raises(PeticionInvalida):
        meses_de_query(texto)


def test_un_rango_que_empieza_antes_del_año_1_es_400() -> None:
    from contextos.informes.entrada.peticion import comprobar_rango

    comprobar_rango(Mes(1, 12), 12)  # de 0001-01 a 0001-12: existe
    with pytest.raises(PeticionInvalida):
        comprobar_rango(Mes(1, 3), 24)
