"""ResumenDelMes: las cifras que verá la persona y las únicas que recibe la IA (ADR 0026, D4).

Lo calcula el dominio a partir de dos copias (el mes y el anterior). La IA solo las comenta: si
el modelo inventara una cifra, no llegaría al email, porque la tabla sale de aquí.
"""

import pytest

from compartido.mes import Mes
from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto
from contextos.resumen_ia.dominio.errores import MesAnteriorIncorrecto
from contextos.resumen_ia.dominio.resumen_del_mes import (
    MAX_PRINCIPALES,
    Comparacion,
    GastoDeCategoria,
    ResumenDelMes,
)
from tests.unit.resumen_ia.dobles import DICIEMBRE, NOVIEMBRE, OCTUBRE, cifras

C = CategoriaGasto


def test_las_cifras_del_mes() -> None:
    resumen = ResumenDelMes.componer(cifras(), None)

    assert resumen.mes == NOVIEMBRE
    assert resumen.ingresos == 200000
    assert resumen.gastos == 150000
    assert resumen.ahorro == 50000
    assert resumen.tasa_ahorro_puntos_basicos == 2500
    assert (resumen.fijos, resumen.variables) == (90000, 60000)
    assert resumen.num_transacciones == 12
    assert resumen.anterior is None


def test_el_ahorro_puede_ser_negativo() -> None:
    resumen = ResumenDelMes.componer(cifras(ingresos=1000, gastos=150000, tasa=-14900), None)

    assert resumen.ahorro == -149000


def test_las_tres_categorias_principales_con_su_peso() -> None:
    resumen = ResumenDelMes.componer(cifras(), None)

    assert MAX_PRINCIPALES == 3
    assert resumen.principales == (
        GastoDeCategoria(C.VIVIENDA, 80000, 5333),  # 53,33 %
        GastoDeCategoria(C.ALIMENTACION, 40000, 2667),  # 26,666... → 26,67 %
        GastoDeCategoria(C.OCIO, 20000, 1333),
    )


def test_un_empate_se_ordena_por_el_codigo_de_la_categoria() -> None:
    por_categoria = {C.ROPA: 500, C.OCIO: 500, C.SALUD: 500, C.TRANSPORTE: 500}

    resumen = ResumenDelMes.componer(
        cifras(gastos=2000, fijos=0, variables=2000, por_categoria=por_categoria), None
    )

    assert [p.categoria for p in resumen.principales] == [C.OCIO, C.ROPA, C.SALUD]
    assert {p.peso_puntos_basicos for p in resumen.principales} == {2500}


def test_el_peso_se_redondea_al_mas_cercano_y_los_medios_hacia_arriba() -> None:
    # 15.999 de 16.000 = 9.999,375 pb → 9999; 1 de 16.000 = 0,625 pb → 1.
    por_categoria = {C.OCIO: 1, C.ROPA: 15999}
    resumen = ResumenDelMes.componer(
        cifras(gastos=16000, fijos=0, variables=16000, por_categoria=por_categoria), None
    )

    assert [p.peso_puntos_basicos for p in resumen.principales] == [9999, 1]

    # Justo en la mitad: 1 de 20.000 = 0,5 pb → 1; 19.999 de 20.000 = 9.999,5 pb → 10000.
    por_categoria = {C.OCIO: 1, C.ROPA: 19999}
    resumen = ResumenDelMes.componer(
        cifras(gastos=20000, fijos=0, variables=20000, por_categoria=por_categoria), None
    )

    assert [p.peso_puntos_basicos for p in resumen.principales] == [10000, 1]


def test_un_mes_sin_gastos_no_tiene_principales() -> None:
    resumen = ResumenDelMes.componer(
        cifras(gastos=0, fijos=0, variables=0, por_categoria={}, tasa=10000), None
    )

    assert resumen.principales == ()


def test_la_comparacion_con_el_mes_anterior() -> None:
    resumen = ResumenDelMes.componer(cifras(), cifras(OCTUBRE, gastos=120000, tasa=4000))

    assert resumen.anterior == Comparacion(
        mes=OCTUBRE,
        gastos=120000,
        diferencia_gastos=30000,
        variacion_gastos_puntos_basicos=2500,  # +25 %
        tasa_ahorro_puntos_basicos=4000,
    )


def test_una_bajada_de_gastos_se_redondea_alejandose_de_cero() -> None:
    # 150.000 frente a 180.000: -16,666... % → -16,67 % (-1667), no -1666.
    resumen = ResumenDelMes.componer(cifras(), cifras(OCTUBRE, gastos=180000))

    assert resumen.anterior is not None
    assert resumen.anterior.diferencia_gastos == -30000
    assert resumen.anterior.variacion_gastos_puntos_basicos == -1667


def test_sin_gastos_el_mes_anterior_no_hay_variacion() -> None:
    anterior = cifras(OCTUBRE, gastos=0, fijos=0, variables=0, por_categoria={}, tasa=10000)

    resumen = ResumenDelMes.componer(cifras(), anterior)

    assert resumen.anterior is not None
    assert resumen.anterior.diferencia_gastos == 150000
    assert resumen.anterior.variacion_gastos_puntos_basicos is None


def test_un_mes_anterior_sin_movimientos_no_se_compara() -> None:
    vacio = cifras(
        OCTUBRE,
        ingresos=0,
        gastos=0,
        fijos=0,
        variables=0,
        por_categoria={},
        tasa=None,
        num_transacciones=0,
    )

    assert ResumenDelMes.componer(cifras(), vacio).anterior is None


def test_enero_se_compara_con_el_diciembre_del_ano_anterior() -> None:
    enero = Mes(2027, 1)

    resumen = ResumenDelMes.componer(cifras(enero), cifras(DICIEMBRE, gastos=100000))

    assert resumen.anterior is not None
    assert resumen.anterior.mes == DICIEMBRE
    assert resumen.anterior.variacion_gastos_puntos_basicos == 5000


@pytest.mark.parametrize("mes", [NOVIEMBRE, DICIEMBRE])
def test_el_anterior_tiene_que_ser_el_mes_anterior(mes: Mes) -> None:
    with pytest.raises(MesAnteriorIncorrecto):
        ResumenDelMes.componer(cifras(), cifras(mes))
