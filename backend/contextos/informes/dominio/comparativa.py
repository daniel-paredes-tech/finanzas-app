"""Comparativa de un mes con el anterior y con la media de los 3 anteriores (ADR 0021, B7).

Función pura sobre los resúmenes ya calculados. La media usa **solo los meses con datos**
(`num_transacciones > 0`) de los 3 anteriores; sin ninguno, `None`. Una categoría que falta en
un mes vale 0 en ese mes. Las categorías van en orden alfabético: informes no conoce el
catálogo (ADR 0017) y no separa las de ingreso de las de gasto.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from compartido.mes import Mes
from contextos.informes.dominio.redondeo import dividir_redondeando
from contextos.informes.dominio.resumen_mensual import ResumenMensual

MESES_DE_LA_MEDIA = 3


@dataclass(frozen=True, slots=True)
class FilaDeComparativa:
    actual: int
    anterior: int
    media: int | None


@dataclass(frozen=True, slots=True)
class Comparativa:
    mes: Mes
    mes_anterior: Mes
    meses_en_la_media: int
    ingresos: FilaDeComparativa
    gastos: FilaDeComparativa
    categorias: tuple[tuple[str, FilaDeComparativa], ...]


def comparar(mes: Mes, resumenes: Mapping[Mes, ResumenMensual]) -> Comparativa:
    def de(m: Mes) -> ResumenMensual:
        return resumenes.get(m) or ResumenMensual(m)

    actual = de(mes)
    anterior = de(mes.desplazar(-1))
    con_datos = [
        r
        for r in (de(mes.desplazar(-n)) for n in range(1, MESES_DE_LA_MEDIA + 1))
        if r.num_transacciones > 0
    ]

    def fila(valor: Callable[[ResumenMensual], int]) -> FilaDeComparativa:
        media = (
            dividir_redondeando(sum(valor(r) for r in con_datos), len(con_datos))
            if con_datos
            else None
        )
        return FilaDeComparativa(actual=valor(actual), anterior=valor(anterior), media=media)

    # El mes anterior no hace falta aparte: si tiene categorías, tiene datos y está en con_datos.
    nombres = sorted({c for r in (actual, *con_datos) for c in r.por_categoria})
    categorias = tuple((nombre, fila(_de_categoria(nombre))) for nombre in nombres)
    return Comparativa(
        mes=mes,
        mes_anterior=mes.desplazar(-1),
        meses_en_la_media=len(con_datos),
        ingresos=fila(lambda r: r.ingresos),
        gastos=fila(lambda r: r.gastos),
        categorias=categorias,
    )


def _de_categoria(nombre: str) -> Callable[[ResumenMensual], int]:
    def valor(resumen: ResumenMensual) -> int:
        return resumen.por_categoria.get(nombre, 0)

    return valor
