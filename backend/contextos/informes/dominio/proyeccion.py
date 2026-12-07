"""Proyección a fin de mes y "cuánto puedo gastar hoy" (ADR 0021). Función pura.

- Variables **hasta hoy** (fecha ≤ hoy): se extrapolan a todo el mes.
- Variables **futuros** (fecha > hoy): se suman tal cual, ya se sabe que se gastarán.
- Fijos e ingresos: todos los del mes, con la fecha que tengan.
- `proyeccion = fijos + recurrentes + redondear(hastaHoy × díasDelMes ÷ díaDeHoy) + futuros`
- `puedoGastarHoy = suelo((ingresos − fijos − recurrentes − hastaHoy − futuros) ÷ díasRestantes)`,
  o `None` sin ingresos (`SIN_INGRESOS`): a principio de mes no hay que dar avisos falsos.

`díaDeHoy` es al menos 1 y `díasRestantes` (incluido hoy) también: nunca se divide entre 0.
"""

from __future__ import annotations

import calendar
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from compartido.mes import Mes
from contextos.informes.dominio.errores import MovimientoInvalido
from contextos.informes.dominio.movimiento import Movimiento, Naturaleza, TipoMovimiento
from contextos.informes.dominio.redondeo import dividir_redondeando


class ProyeccionInvalida(ValueError):
    """Un dato de entrada de la proyección no cumple las reglas. Sin importes en el mensaje."""


class MotivoSinPuedoGastar(StrEnum):
    SIN_INGRESOS = "SIN_INGRESOS"


@dataclass(frozen=True, slots=True)
class Proyeccion:
    mes: Mes
    hoy: date
    dias_del_mes: int
    dias_transcurridos: int
    dias_restantes: int
    ingresos: int
    fijos: int
    recurrentes_pendientes: int
    variables_hasta_hoy: int
    variables_futuros: int
    proyeccion_gastos: int
    puedo_gastar_hoy: int | None
    motivo_sin_puedo_gastar: MotivoSinPuedoGastar | None


def calcular_proyeccion(
    hoy: date, movimientos: Iterable[Movimiento], recurrentes_pendientes: int = 0
) -> Proyeccion:
    if type(recurrentes_pendientes) is not int or recurrentes_pendientes < 0:
        raise ProyeccionInvalida("recurrentes_pendientes debe ser un entero no negativo.")
    mes = Mes.de_fecha(hoy)
    dias_del_mes = calendar.monthrange(hoy.year, hoy.month)[1]
    dias_transcurridos = hoy.day
    dias_restantes = dias_del_mes - hoy.day + 1

    ingresos = fijos = hasta_hoy = futuros = 0
    for movimiento in movimientos:
        if movimiento.mes != mes:
            raise MovimientoInvalido("Un movimiento de otro mes en la proyección.")
        importe = movimiento.importe_centimos
        if movimiento.tipo is TipoMovimiento.INGRESO:
            ingresos += importe
        elif movimiento.naturaleza is Naturaleza.FIJO:
            fijos += importe
        elif movimiento.fecha <= hoy:
            hasta_hoy += importe
        else:
            futuros += importe

    extrapolado = dividir_redondeando(hasta_hoy * dias_del_mes, dias_transcurridos)
    proyeccion = fijos + recurrentes_pendientes + extrapolado + futuros

    puedo: int | None = None
    motivo: MotivoSinPuedoGastar | None = MotivoSinPuedoGastar.SIN_INGRESOS
    if ingresos > 0:
        disponible = ingresos - fijos - recurrentes_pendientes - hasta_hoy - futuros
        puedo = disponible // dias_restantes  # suelo, también con negativos
        motivo = None

    return Proyeccion(
        mes=mes,
        hoy=hoy,
        dias_del_mes=dias_del_mes,
        dias_transcurridos=dias_transcurridos,
        dias_restantes=dias_restantes,
        ingresos=ingresos,
        fijos=fijos,
        recurrentes_pendientes=recurrentes_pendientes,
        variables_hasta_hoy=hasta_hoy,
        variables_futuros=futuros,
        proyeccion_gastos=proyeccion,
        puedo_gastar_hoy=puedo,
        motivo_sin_puedo_gastar=motivo,
    )
