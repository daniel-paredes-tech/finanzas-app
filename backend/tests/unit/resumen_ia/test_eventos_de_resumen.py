"""Validación en el borde de `ResumenMensualRecalculado` en resumen-ia (ADR 0026, D1).

El caso feliz con el evento real de informes está en tests/contratos/test_resumen_ia.py. Aquí,
lo que no cumple el contrato: `EventoNoValido`, con un motivo **sin valores** (irá a los logs).
"""

import copy
from typing import Any

import pytest

from compartido.mes import Mes
from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto
from contextos.resumen_ia.entrada.eventos_de_resumen import EventoNoValido, leer_resumen
from tests.unit.resumen_ia.dobles import EVENTO, USUARIO


def con(ruta: str, valor: object) -> dict[str, Any]:
    """Una copia del evento con `valor` en `ruta` ("detail.resumen.mes"); `...` lo quita."""
    evento = copy.deepcopy(EVENTO)
    *padres, hoja = ruta.split(".")
    destino = evento
    for parte in padres:
        destino = destino[parte]
    if valor is ...:
        del destino[hoja]
    else:
        destino[hoja] = valor
    return evento


def test_lee_las_cifras_y_solo_las_categorias_de_gasto() -> None:
    usuario, version, cifras = leer_resumen(EVENTO)

    assert (usuario, version) == (USUARIO, 4)
    assert cifras.mes == Mes(2026, 11)
    assert (cifras.ingresos, cifras.gastos, cifras.fijos, cifras.variables) == (
        200000,
        150000,
        90000,
        60000,
    )
    assert cifras.gasto_por_categoria == {
        CategoriaGasto.VIVIENDA: 80000,
        CategoriaGasto.OCIO: 70000,
    }
    assert cifras.tasa_ahorro_puntos_basicos == 2500
    assert cifras.num_transacciones == 12


def test_la_tasa_puede_ser_nula() -> None:
    _, _, cifras = leer_resumen(con("detail.resumen.tasaAhorroPuntosBasicos", None))

    assert cifras.tasa_ahorro_puntos_basicos is None


@pytest.mark.parametrize(
    ("ruta", "valor"),
    [
        ("source", "finanzas.transacciones"),
        ("detail-type", "TransaccionRegistrada"),
        ("detail", ...),
        ("detail.version", 2),
        ("detail.version", True),
        ("detail.usuarioId", ...),
        ("detail.usuarioId", "USER#otro"),
        ("detail.usuarioId", ""),
        ("detail.resumen", ...),
        ("detail.resumen", "texto"),
        ("detail.resumen.mes", "2026-13"),
        ("detail.resumen.version", 0),
        ("detail.resumen.version", True),
        ("detail.resumen.version", ...),
        ("detail.resumen.ingresos", -1),
        ("detail.resumen.gastos", 1.5),
        ("detail.resumen.fijos", "90000"),
        ("detail.resumen.variables", ...),
        ("detail.resumen.numTransacciones", -1),
        ("detail.resumen.tasaAhorroPuntosBasicos", "25 %"),
        ("detail.resumen.tasaAhorroPuntosBasicos", ...),
        ("detail.resumen.porCategoria", []),
        ("detail.resumen.porCategoria", {"ocio": 1}),
        ("detail.resumen.porCategoria", {"OCIO": 0}),
        ("detail.resumen.porCategoria", {"OCIO": True}),
    ],
)
def test_rechaza_lo_que_no_cumple_el_contrato(ruta: str, valor: object) -> None:
    with pytest.raises(EventoNoValido):
        leer_resumen(con(ruta, valor))


def test_el_motivo_no_lleva_valores() -> None:
    with pytest.raises(EventoNoValido) as error:
        leer_resumen(con("detail.resumen.ingresos", -987654))

    assert "987654" not in str(error.value)
    assert USUARIO not in str(error.value)
