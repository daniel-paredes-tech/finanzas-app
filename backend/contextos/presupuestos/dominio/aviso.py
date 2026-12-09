"""Qué presupuestos hay que avisar con el resumen de un mes (ADR 0022).

Función pura: recibe los presupuestos, lo gastado por categoría y los dos meses, y devuelve los
avisos. Que cada aviso se envíe **una sola vez** por categoría y mes no es cosa del dominio: lo
garantiza la marca condicional del caso de uso.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from compartido.mes import Mes
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.presupuesto import Presupuesto


@dataclass(frozen=True, slots=True)
class AvisoDePresupuesto:
    categoria: CategoriaGasto
    mes: Mes
    limite_centimos: int
    gastado_centimos: int


def avisos_por_superar(
    presupuestos: Iterable[Presupuesto],
    gastado_por_categoria: Mapping[str, int],
    mes: Mes,
    mes_actual: Mes,
) -> list[AvisoDePresupuesto]:
    """Un aviso por presupuesto superado en `mes`, ordenados por categoría.

    Un mes ya pasado no se avisa (decisión D6): corregir un gasto antiguo no debe mandar un
    email de un mes cerrado. Un mes futuro sí (gastos con fecha futura).
    """
    if mes < mes_actual:
        return []
    avisos = [
        AvisoDePresupuesto(p.categoria, mes, p.limite_centimos, gastado)
        for p in presupuestos
        if p.superado_por(gastado := gastado_por_categoria.get(p.categoria.value, 0))
    ]
    return sorted(avisos, key=lambda a: a.categoria.value)
