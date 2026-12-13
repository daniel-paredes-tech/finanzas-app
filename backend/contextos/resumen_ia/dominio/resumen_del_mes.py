"""ResumenDelMes: las cifras que verá la persona y las únicas que recibe la IA (ADR 0026, D4).

Se compone a partir de dos copias, la del mes y la del anterior. La IA solo comenta estas cifras:
la tabla del email sale de aquí, así que una cifra inventada por el modelo no llega a la persona.

Proporciones en puntos básicos (10000 = 100 %), enteros: los medios se redondean alejándose de
cero (0,5 → 1; -0,5 → -1), igual en subidas y bajadas.
"""

from __future__ import annotations

from dataclasses import dataclass

from compartido.mes import Mes
from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto
from contextos.resumen_ia.dominio.cifras_del_mes import CifrasDelMes
from contextos.resumen_ia.dominio.errores import MesAnteriorIncorrecto

MAX_PRINCIPALES = 3
_PUNTOS_BASICOS = 10000


@dataclass(frozen=True, slots=True)
class GastoDeCategoria:
    categoria: CategoriaGasto
    centimos: int
    peso_puntos_basicos: int  # sobre el gasto total del mes


@dataclass(frozen=True, slots=True)
class Comparacion:
    """El mes anterior, frente al que se compara el gasto."""

    mes: Mes
    gastos: int
    diferencia_gastos: int  # gastos del mes - gastos del anterior
    variacion_gastos_puntos_basicos: int | None  # None si el anterior no tuvo gastos
    tasa_ahorro_puntos_basicos: int | None


@dataclass(frozen=True, slots=True)
class ResumenDelMes:
    mes: Mes
    ingresos: int
    gastos: int
    ahorro: int  # ingresos - gastos: puede ser negativo
    tasa_ahorro_puntos_basicos: int | None
    fijos: int
    variables: int
    principales: tuple[GastoDeCategoria, ...]
    anterior: Comparacion | None  # None si no hay mes anterior con movimientos
    num_transacciones: int

    @classmethod
    def componer(cls, actual: CifrasDelMes, anterior: CifrasDelMes | None) -> ResumenDelMes:
        if anterior is not None and anterior.mes != actual.mes.desplazar(-1):
            raise MesAnteriorIncorrecto("Solo se compara con el mes anterior.")
        return cls(
            mes=actual.mes,
            ingresos=actual.ingresos,
            gastos=actual.gastos,
            ahorro=actual.ingresos - actual.gastos,
            tasa_ahorro_puntos_basicos=actual.tasa_ahorro_puntos_basicos,
            fijos=actual.fijos,
            variables=actual.variables,
            principales=_principales(actual),
            anterior=_comparar(actual, anterior),
            num_transacciones=actual.num_transacciones,
        )


def _principales(cifras: CifrasDelMes) -> tuple[GastoDeCategoria, ...]:
    if cifras.gastos == 0:
        return ()
    # Mayor gasto primero; a igual gasto, por el código de la categoría (orden estable).
    ordenadas = sorted(cifras.gasto_por_categoria.items(), key=lambda par: (-par[1], par[0].value))
    return tuple(
        GastoDeCategoria(categoria, centimos, _proporcion(centimos, cifras.gastos))
        for categoria, centimos in ordenadas[:MAX_PRINCIPALES]
    )


def _comparar(actual: CifrasDelMes, anterior: CifrasDelMes | None) -> Comparacion | None:
    if anterior is None or not anterior.tiene_movimientos:
        return None
    diferencia = actual.gastos - anterior.gastos
    return Comparacion(
        mes=anterior.mes,
        gastos=anterior.gastos,
        diferencia_gastos=diferencia,
        variacion_gastos_puntos_basicos=(
            _proporcion(diferencia, anterior.gastos) if anterior.gastos else None
        ),
        tasa_ahorro_puntos_basicos=anterior.tasa_ahorro_puntos_basicos,
    )


def _proporcion(parte: int, total: int) -> int:
    """parte / total en puntos básicos, redondeando los medios alejándose de cero.

    Con enteros (nada de float): round(x) de Python redondea los medios al par (0,5 → 0).
    """
    signo = -1 if parte < 0 else 1
    return signo * ((2 * abs(parte) * _PUNTOS_BASICOS + total) // (2 * total))
