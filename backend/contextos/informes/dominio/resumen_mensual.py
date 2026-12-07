"""El resumen de un mes, calculado siempre desde cero con sus movimientos (CLAUDE.md 3.5)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from compartido.mes import Mes
from contextos.informes.dominio.errores import MovimientoInvalido
from contextos.informes.dominio.movimiento import Movimiento, Naturaleza, TipoMovimiento
from contextos.informes.dominio.tasa_ahorro import tasa_ahorro_puntos_basicos


@dataclass(frozen=True, slots=True)
class ResumenMensual:
    mes: Mes
    ingresos: int = 0
    gastos: int = 0
    fijos: int = 0
    variables: int = 0
    # Céntimos por categoría (gastos e ingresos) y por método (solo gastos). Sin las que dan 0.
    por_categoria: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))
    por_metodo_pago: Mapping[str, int] = field(default_factory=lambda: MappingProxyType({}))
    num_transacciones: int = 0

    @property
    def tasa_ahorro_puntos_basicos(self) -> int | None:
        return tasa_ahorro_puntos_basicos(self.ingresos, self.gastos)

    @classmethod
    def calcular(cls, mes: Mes, movimientos: Iterable[Movimiento]) -> ResumenMensual:
        ingresos = fijos = variables = num = 0
        por_categoria: dict[str, int] = {}
        por_metodo: dict[str, int] = {}
        for movimiento in movimientos:
            if movimiento.mes != mes:
                raise MovimientoInvalido("Un movimiento de otro mes en el resumen.")
            num += 1
            importe = movimiento.importe_centimos
            categoria = movimiento.categoria
            por_categoria[categoria] = por_categoria.get(categoria, 0) + importe
            if movimiento.tipo is TipoMovimiento.INGRESO:
                ingresos += importe
                continue
            metodo = movimiento.metodo_pago
            por_metodo[metodo] = por_metodo.get(metodo, 0) + importe
            if movimiento.naturaleza is Naturaleza.FIJO:
                fijos += importe
            else:
                variables += importe
        return cls(
            mes=mes,
            ingresos=ingresos,
            gastos=fijos + variables,
            fijos=fijos,
            variables=variables,
            por_categoria=MappingProxyType(dict(sorted(por_categoria.items()))),
            por_metodo_pago=MappingProxyType(dict(sorted(por_metodo.items()))),
            num_transacciones=num,
        )
