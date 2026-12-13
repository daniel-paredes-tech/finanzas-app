"""Validación en el borde de `ResumenMensualRecalculado` (consumidor: copia-resumen-ia).

Resumen-ia lee solo lo que necesita para el email: el usuario, la versión del resumen y sus
agregados. De `porCategoria` se queda con las categorías de gasto (también trae las de ingreso)
y no copia `porMetodoPago` (minimización). No importa nada de informes (CLAUDE.md 3.2).

Lo que no cumple el contrato es `EventoNoValido`, con un motivo **sin valores**: irá a
reintentos y a la cola de fallidos.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from compartido.mes import Mes, MesInvalido
from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto
from contextos.resumen_ia.dominio.cifras_del_mes import CifrasDelMes
from contextos.resumen_ia.dominio.errores import CifrasNoValidas

FUENTE = "finanzas.informes"
TIPO = "ResumenMensualRecalculado"
# El consumidor acepta la versión actual y la anterior (CLAUDE.md 3.4): hoy solo hay la 1.
VERSIONES_ACEPTADAS = frozenset({1})
_ID_OPACO = re.compile(r"[!-~]{1,128}")
_CODIGO = re.compile(r"[A-Z][A-Z_]{0,39}")
_IMPORTES = ("ingresos", "gastos", "fijos", "variables", "numTransacciones")


class EventoNoValido(ValueError):
    """El evento no cumple el contrato."""


def leer_resumen(evento: Mapping[str, Any]) -> tuple[str, int, CifrasDelMes]:
    """(usuario, versión del resumen, cifras del mes)."""
    if evento.get("source") != FUENTE or evento.get("detail-type") != TIPO:
        raise EventoNoValido("source o detail-type inesperado.")
    detalle = evento.get("detail")
    if not isinstance(detalle, Mapping):
        raise EventoNoValido("Sin detail.")
    version = detalle.get("version")
    if type(version) is not int or version not in VERSIONES_ACEPTADAS:
        raise EventoNoValido("Versión del evento no aceptada.")
    usuario = detalle.get("usuarioId")
    if not isinstance(usuario, str) or not _ID_OPACO.fullmatch(usuario) or "#" in usuario:
        raise EventoNoValido("usuarioId no válido.")
    resumen = detalle.get("resumen")
    if not isinstance(resumen, Mapping):
        raise EventoNoValido("Sin resumen.")
    try:
        mes = Mes.desde_texto(resumen.get("mes"))
    except MesInvalido:
        raise EventoNoValido("mes no válido.") from None
    version_resumen = resumen.get("version")
    if type(version_resumen) is not int or version_resumen < 1:
        raise EventoNoValido("version del resumen no válida.")
    if any(campo not in resumen for campo in (*_IMPORTES, "tasaAhorroPuntosBasicos")):
        raise EventoNoValido("Faltan cifras en el resumen.")
    try:
        cifras = CifrasDelMes(
            mes=mes,
            ingresos=resumen["ingresos"],
            gastos=resumen["gastos"],
            fijos=resumen["fijos"],
            variables=resumen["variables"],
            gasto_por_categoria=_gasto_por_categoria(resumen.get("porCategoria")),
            tasa_ahorro_puntos_basicos=resumen["tasaAhorroPuntosBasicos"],
            num_transacciones=resumen["numTransacciones"],
        )
    except CifrasNoValidas:
        raise EventoNoValido("Cifras del resumen no válidas.") from None
    return usuario, version_resumen, cifras


def _gasto_por_categoria(valor: object) -> dict[CategoriaGasto, int]:
    if not isinstance(valor, Mapping):
        raise EventoNoValido("porCategoria no válido.")
    gasto: dict[CategoriaGasto, int] = {}
    for codigo, centimos in valor.items():
        if not isinstance(codigo, str) or not _CODIGO.fullmatch(codigo):
            raise EventoNoValido("Categoría no válida en porCategoria.")
        if type(centimos) is not int or centimos < 1:
            raise EventoNoValido("Importe no válido en porCategoria.")
        categoria = CategoriaGasto.desde_texto(codigo)
        if categoria is not None:  # las de ingreso no entran en la copia
            gasto[categoria] = centimos
    return gasto
