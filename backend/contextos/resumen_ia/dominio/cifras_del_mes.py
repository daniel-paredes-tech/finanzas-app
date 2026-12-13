"""CifrasDelMes: la copia de los agregados de un mes que guarda resumen-ia (ADR 0026, D1).

Sale del evento `ResumenMensualRecalculado` (informes es el dueño del `SUMMARY#`; resumen-ia
guarda su propia copia mínima). Solo lo necesario para el resumen: sin métodos de pago.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from compartido.mes import Mes
from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto
from contextos.resumen_ia.dominio.errores import CifrasNoValidas


@dataclass(frozen=True, slots=True)
class CifrasDelMes:
    mes: Mes
    ingresos: int
    gastos: int
    fijos: int
    variables: int
    gasto_por_categoria: Mapping[CategoriaGasto, int]
    # (ingresos - gastos) / ingresos en puntos básicos (10000 = 100 %); None sin ingresos. La
    # calcula informes y se copia tal cual: no se repite aquí la regla.
    tasa_ahorro_puntos_basicos: int | None
    num_transacciones: int

    def __post_init__(self) -> None:
        for nombre in ("ingresos", "gastos", "fijos", "variables", "num_transacciones"):
            if not _es_entero(getattr(self, nombre)) or getattr(self, nombre) < 0:
                raise CifrasNoValidas(f"{nombre} debe ser un entero no negativo.")
        tasa = self.tasa_ahorro_puntos_basicos
        if tasa is not None and not _es_entero(tasa):
            raise CifrasNoValidas("La tasa de ahorro debe ser un entero o nula.")
        for categoria, centimos in self.gasto_por_categoria.items():
            if not isinstance(categoria, CategoriaGasto):
                raise CifrasNoValidas("Categoría de gasto no válida.")
            if not _es_entero(centimos) or centimos < 1:
                raise CifrasNoValidas("El gasto de una categoría debe ser un entero positivo.")

    @property
    def tiene_movimientos(self) -> bool:
        return self.num_transacciones > 0


def _es_entero(valor: object) -> bool:
    """bool es subclase de int en Python: True no es un importe."""
    return type(valor) is int
