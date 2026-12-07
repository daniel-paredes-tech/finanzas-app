"""Traduce los cambios de los ítems `SUMMARY#` en `ResumenMensualRecalculado` (ADR 0015 y 0017).

Lo usa el publicador con las imágenes del stream. El ítem pasa por `desde_item` (upcasters de
este contexto). Un `REMOVE` no produce evento: los resúmenes no se borran (un mes sin
movimientos queda en ceros), y si algún día se borrara uno no habría nada que contar.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from compartido.eventos import EventoTraducido, TipoDeCambio
from contextos.informes.infraestructura.instantes import a_texto
from contextos.informes.infraestructura.item_resumen import ResumenCorrupto, desde_item

FUENTE = "finanzas.informes"
NOMBRE = "ResumenMensualRecalculado"
VERSION_DEL_EVENTO = 1
_PREFIJO_PK = "USER#"


def traducir(
    tipo: TipoDeCambio,
    nueva: Mapping[str, Any] | None,
    vieja: Mapping[str, Any] | None,
) -> EventoTraducido | None:
    if tipo is TipoDeCambio.REMOVE:
        return None
    if nueva is None:
        raise ResumenCorrupto("Falta la imagen del resumen en el registro del stream.")
    guardado = desde_item(dict(nueva))
    resumen = guardado.resumen
    correlation_id = nueva.get("correlationId")
    return EventoTraducido(
        fuente=FUENTE,
        nombre=NOMBRE,
        version=VERSION_DEL_EVENTO,
        usuario_id=_usuario(nueva),
        datos={
            "resumen": {
                "mes": str(resumen.mes),
                "version": guardado.version,
                "ingresos": resumen.ingresos,
                "gastos": resumen.gastos,
                "fijos": resumen.fijos,
                "variables": resumen.variables,
                "porCategoria": dict(resumen.por_categoria),
                "porMetodoPago": dict(resumen.por_metodo_pago),
                "tasaAhorroPuntosBasicos": resumen.tasa_ahorro_puntos_basicos,
                "numTransacciones": resumen.num_transacciones,
            }
        },
        correlation_id=correlation_id if isinstance(correlation_id, str) else None,
        ocurrido_en=a_texto(guardado.recalculado_en),
    )


def _usuario(item: Mapping[str, Any]) -> str:
    pk = item.get("PK")
    if not isinstance(pk, str) or not pk.startswith(_PREFIJO_PK) or pk == _PREFIJO_PK:
        raise ResumenCorrupto("PK sin usuario.")
    return pk.removeprefix(_PREFIJO_PK)
