"""La transacción que importacion pide a transacciones por cada fila nueva (ADR 0020, E2).

Valores por defecto: tarjeta en los gastos y transferencia en los ingresos, naturaleza variable,
sin etiquetas. El concepto va a la `nota`. El importe va sin signo: el signo lo dice el tipo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from contextos.importacion.dominio.extracto import FilaDelExtracto, TipoDeFila

ORIGEN = "IMPORTACION"


@dataclass(frozen=True, slots=True)
class SolicitudDeTransaccion:
    id: str
    fecha: date
    tipo: str
    importe_centimos: int
    categoria: str
    metodo_pago: str
    naturaleza_gasto: str | None
    origen: str
    origen_id: str
    nota: str


def solicitud_de(
    fila: FilaDelExtracto, id_transaccion: str, id_importacion: str
) -> SolicitudDeTransaccion:
    es_gasto = fila.tipo is TipoDeFila.GASTO
    return SolicitudDeTransaccion(
        id=id_transaccion,
        fecha=fila.fecha,
        tipo=fila.tipo.value,
        importe_centimos=abs(fila.importe_centimos),
        categoria=fila.categoria,
        metodo_pago="TARJETA" if es_gasto else "TRANSFERENCIA",
        naturaleza_gasto="VARIABLE" if es_gasto else None,
        origen=ORIGEN,
        origen_id=id_importacion,
        nota=fila.concepto,
    )
