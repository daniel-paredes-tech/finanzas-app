"""Traducción entre `ResumenGuardado` y su ítem `SUMMARY#` (ADR 0017).

Formato (schemaVersion 1):
    PK = USER#<usuario>, SK = SUMMARY#<YYYY-MM>
    tipoEntidad = ResumenMensual, schemaVersion, version, creadoEn, actualizadoEn, recalculadoEn
    mes, ingresos, gastos, fijos, variables, porCategoria (mapa), porMetodoPago (mapa),
    numTransacciones; tasaAhorroPuntosBasicos solo si hay ingresos (sin valor, no se guarda)
    correlationId (opcional): el del evento que provocó el recálculo; lo lleva el publicador al
    `ResumenMensualRecalculado` (ADR 0015, CLAUDE.md 3.6)

La tasa se guarda aunque se pueda calcular: el publicador la lleva al evento y los consumidores
no deberían repetir el cálculo.
"""

from __future__ import annotations

from types import MappingProxyType
from typing import Any

from compartido.enteros import a_entero
from compartido.mes import Mes
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.informes.aplicacion.repositorio_resumenes import ResumenGuardado
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.infraestructura.instantes import a_texto, desde_texto

TIPO_ENTIDAD = "ResumenMensual"
CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=1, pasos={})
PREFIJO_SK = "SUMMARY#"


class ResumenCorrupto(Exception):
    """El resumen guardado no se puede leer. El mensaje no lleva valores del ítem."""


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def sk(mes: Mes) -> str:
    return f"{PREFIJO_SK}{mes}"


def a_item(
    usuario_id: str, guardado: ResumenGuardado, correlation_id: str | None = None
) -> dict[str, Any]:
    resumen = guardado.resumen
    item: dict[str, Any] = {
        "PK": pk(usuario_id),
        "SK": sk(resumen.mes),
        "tipoEntidad": TIPO_ENTIDAD,
        "schemaVersion": CADENA.version_actual,
        "version": guardado.version,
        "creadoEn": a_texto(guardado.creado_en),
        "actualizadoEn": a_texto(guardado.recalculado_en),
        "recalculadoEn": a_texto(guardado.recalculado_en),
        "mes": str(resumen.mes),
        "ingresos": resumen.ingresos,
        "gastos": resumen.gastos,
        "fijos": resumen.fijos,
        "variables": resumen.variables,
        "porCategoria": dict(resumen.por_categoria),
        "porMetodoPago": dict(resumen.por_metodo_pago),
        "numTransacciones": resumen.num_transacciones,
    }
    tasa = resumen.tasa_ahorro_puntos_basicos
    if tasa is not None:
        item["tasaAhorroPuntosBasicos"] = tasa
    if correlation_id:
        item["correlationId"] = correlation_id
    return item


def desde_item(item: dict[str, Any]) -> ResumenGuardado:
    try:
        actual = CADENA.actualizar(item)
        mes = Mes.desde_texto(actual["mes"])
        if actual["SK"] != sk(mes):
            raise ValueError("La SK no coincide con el mes.")
        resumen = ResumenMensual(
            mes=mes,
            ingresos=a_entero(actual["ingresos"], "ingresos"),
            gastos=a_entero(actual["gastos"], "gastos"),
            fijos=a_entero(actual["fijos"], "fijos"),
            variables=a_entero(actual["variables"], "variables"),
            por_categoria=_mapa(actual["porCategoria"], "porCategoria"),
            por_metodo_pago=_mapa(actual["porMetodoPago"], "porMetodoPago"),
            num_transacciones=a_entero(actual["numTransacciones"], "numTransacciones"),
        )
        return ResumenGuardado(
            resumen=resumen,
            version=a_entero(actual["version"], "version"),
            creado_en=desde_texto(actual["creadoEn"]),
            recalculado_en=desde_texto(actual["recalculadoEn"]),
        )
    except (KeyError, TypeError, ValueError, ErrorDeUpcasters) as error:
        raise ResumenCorrupto(f"Resumen no válido ({type(error).__name__}).") from None


def _mapa(valor: object, atributo: str) -> MappingProxyType[str, int]:
    if not isinstance(valor, dict):
        raise TypeError(f"{atributo} no es un mapa.")
    return MappingProxyType(
        {str(clave): a_entero(importe, atributo) for clave, importe in sorted(valor.items())}
    )
