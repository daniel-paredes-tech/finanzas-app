"""Comparativa de un mes frente al anterior y a la media de los 3 anteriores (ADR 0021, B7)."""

from types import MappingProxyType

from compartido.mes import Mes
from contextos.informes.dominio.comparativa import FilaDeComparativa, comparar
from contextos.informes.dominio.resumen_mensual import ResumenMensual

DIC = Mes(2026, 12)
NOV = Mes(2026, 11)
OCT = Mes(2026, 10)
SEP = Mes(2026, 9)


def resumen(
    mes: Mes, ingresos: int = 0, gastos: int = 0, num: int = 1, **categorias: int
) -> ResumenMensual:
    return ResumenMensual(
        mes=mes,
        ingresos=ingresos,
        gastos=gastos,
        variables=gastos,
        por_categoria=MappingProxyType(dict(categorias)),
        num_transacciones=num,
    )


def por_categoria(comparativa: object) -> dict[str, FilaDeComparativa]:
    return dict(comparativa.categorias)  # type: ignore[attr-defined]


def test_sin_historia_todo_es_cero_y_no_hay_media() -> None:
    comparativa = comparar(DIC, {})

    assert comparativa.mes == DIC
    assert comparativa.mes_anterior == NOV
    assert comparativa.meses_en_la_media == 0
    assert comparativa.ingresos == FilaDeComparativa(actual=0, anterior=0, media=None)
    assert comparativa.gastos == FilaDeComparativa(actual=0, anterior=0, media=None)
    assert comparativa.categorias == ()


def test_solo_el_mes_actual_tiene_datos() -> None:
    comparativa = comparar(DIC, {DIC: resumen(DIC, ingresos=200000, gastos=1500, OCIO=1500)})

    assert comparativa.meses_en_la_media == 0
    assert comparativa.gastos == FilaDeComparativa(actual=1500, anterior=0, media=None)
    assert por_categoria(comparativa) == {
        "OCIO": FilaDeComparativa(actual=1500, anterior=0, media=None)
    }


def test_con_tres_meses_de_historia() -> None:
    resumenes = {
        SEP: resumen(SEP, gastos=30000, OCIO=1000),
        OCT: resumen(OCT, gastos=40000, RESTAURANTES=3000),
        NOV: resumen(NOV, gastos=50000, OCIO=2000),
        DIC: resumen(DIC, gastos=45000, OCIO=1500),
    }

    comparativa = comparar(DIC, resumenes)

    assert comparativa.meses_en_la_media == 3
    assert comparativa.gastos == FilaDeComparativa(actual=45000, anterior=50000, media=40000)
    assert por_categoria(comparativa) == {
        # Un mes sin la categoría cuenta como 0 en la media: (1000 + 0 + 2000) ÷ 3.
        "OCIO": FilaDeComparativa(actual=1500, anterior=2000, media=1000),
        # Solo en octubre: aparece, con 0 este mes.
        "RESTAURANTES": FilaDeComparativa(actual=0, anterior=0, media=1000),
    }


def test_la_media_solo_usa_los_meses_con_datos() -> None:
    """Con un mes vacío entre medias, la media se divide entre 2, no entre 3."""
    resumenes = {SEP: resumen(SEP, gastos=30000), NOV: resumen(NOV, gastos=50000)}

    comparativa = comparar(DIC, resumenes)

    assert comparativa.meses_en_la_media == 2
    assert comparativa.gastos.media == 40000


def test_un_resumen_sin_transacciones_no_cuenta_para_la_media() -> None:
    """Un mes cuyos movimientos se borraron todos tiene SUMMARY, pero no tiene datos."""
    resumenes = {OCT: resumen(OCT, num=0), NOV: resumen(NOV, gastos=50000)}

    comparativa = comparar(DIC, resumenes)

    assert comparativa.meses_en_la_media == 1
    assert comparativa.gastos.media == 50000


def test_la_media_redondea_al_centimo_con_el_medio_hacia_arriba() -> None:
    resumenes = {
        OCT: resumen(OCT, gastos=1, OCIO=1),
        NOV: resumen(NOV, gastos=2, OCIO=2),
    }

    comparativa = comparar(DIC, resumenes)

    assert comparativa.gastos.media == 2  # 3 ÷ 2 = 1,5 → 2
    resumenes[SEP] = resumen(SEP, gastos=1)
    assert comparar(DIC, resumenes).gastos.media == 1  # 4 ÷ 3 = 1,33… → 1


def test_los_meses_mas_antiguos_o_posteriores_no_cuentan() -> None:
    resumenes = {
        Mes(2026, 8): resumen(Mes(2026, 8), gastos=99999),  # cuatro meses antes
        Mes(2027, 1): resumen(Mes(2027, 1), gastos=99999),  # posterior
        NOV: resumen(NOV, gastos=50000),
    }

    comparativa = comparar(DIC, resumenes)

    assert comparativa.meses_en_la_media == 1
    assert comparativa.gastos == FilaDeComparativa(actual=0, anterior=50000, media=50000)


def test_al_cambiar_de_anio() -> None:
    enero = Mes(2027, 1)
    resumenes = {
        DIC: resumen(DIC, ingresos=210000, gastos=60000),
        OCT: resumen(OCT, ingresos=190000),
    }

    comparativa = comparar(enero, resumenes)

    assert comparativa.mes_anterior == DIC
    assert comparativa.meses_en_la_media == 2
    assert comparativa.ingresos == FilaDeComparativa(actual=0, anterior=210000, media=200000)


def test_las_categorias_van_en_orden_alfabetico() -> None:
    resumenes = {DIC: resumen(DIC, TRANSPORTE=1, OCIO=1), NOV: resumen(NOV, ALIMENTACION=1)}

    comparativa = comparar(DIC, resumenes)

    assert [categoria for categoria, _ in comparativa.categorias] == [
        "ALIMENTACION",
        "OCIO",
        "TRANSPORTE",
    ]
