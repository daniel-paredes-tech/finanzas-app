"""Del dominio de informes al JSON del contrato (`ResumenDelMes`, `Evolucion`, `Proyeccion`,
`Comparativa`)."""

from __future__ import annotations

from datetime import UTC
from typing import Any

from contextos.informes.aplicacion.obtener_resumen_del_mes import VistaDelResumen
from contextos.informes.dominio.comparativa import Comparativa, FilaDeComparativa
from contextos.informes.dominio.proyeccion import Proyeccion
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


def proyeccion_a_json(p: Proyeccion) -> dict[str, Any]:
    return {
        "mes": str(p.mes),
        "hoy": p.hoy.isoformat(),
        "diasDelMes": p.dias_del_mes,
        "diasTranscurridos": p.dias_transcurridos,
        "diasRestantes": p.dias_restantes,
        "ingresos": p.ingresos,
        "fijos": p.fijos,
        "recurrentesPendientes": p.recurrentes_pendientes,
        "variablesHastaHoy": p.variables_hasta_hoy,
        "variablesFuturos": p.variables_futuros,
        "proyeccionGastos": p.proyeccion_gastos,
        "puedoGastarHoy": p.puedo_gastar_hoy,
        "motivoSinPuedoGastar": (
            None if p.motivo_sin_puedo_gastar is None else p.motivo_sin_puedo_gastar.value
        ),
    }


def _fila(fila: FilaDeComparativa) -> dict[str, Any]:
    return {"actual": fila.actual, "anterior": fila.anterior, "media": fila.media}


def comparativa_a_json(c: Comparativa) -> dict[str, Any]:
    return {
        "mes": str(c.mes),
        "mesAnterior": str(c.mes_anterior),
        "mesesEnLaMedia": c.meses_en_la_media,
        "ingresos": _fila(c.ingresos),
        "gastos": _fila(c.gastos),
        "categorias": [{"categoria": nombre} | _fila(fila) for nombre, fila in c.categorias],
    }
