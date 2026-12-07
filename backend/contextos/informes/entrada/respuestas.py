"""Del dominio de informes al JSON del contrato (`ResumenDelMes`, `Evolucion`)."""

from __future__ import annotations

from datetime import UTC
from typing import Any

from contextos.informes.aplicacion.obtener_resumen_del_mes import VistaDelResumen
from contextos.informes.dominio.resumen_mensual import ResumenMensual


def resumen_a_json(vista: VistaDelResumen) -> dict[str, Any]:
    resumen = vista.resumen
    return {
        "mes": str(resumen.mes),
        "ingresos": resumen.ingresos,
        "gastos": resumen.gastos,
        "fijos": resumen.fijos,
        "variables": resumen.variables,
        "porCategoria": dict(resumen.por_categoria),
        "porMetodoPago": dict(resumen.por_metodo_pago),
        "tasaAhorroPuntosBasicos": resumen.tasa_ahorro_puntos_basicos,
        "numTransacciones": resumen.num_transacciones,
        "recalculadoEn": (
            None
            if vista.recalculado_en is None
            else vista.recalculado_en.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        ),
    }


def evolucion_a_json(meses: list[ResumenMensual]) -> dict[str, Any]:
    return {
        "meses": [
            {
                "mes": str(r.mes),
                "ingresos": r.ingresos,
                "gastos": r.gastos,
                "tasaAhorroPuntosBasicos": r.tasa_ahorro_puntos_basicos,
            }
            for r in meses
        ]
    }
