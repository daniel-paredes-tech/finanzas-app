"""Validación en el borde de `ResumenMensualRecalculado` (consumidor: alertas-presupuesto).

Presupuestos lee solo lo que necesita: el usuario, el mes y lo gastado por categoría
(`resumen.porCategoria`, que también trae las de ingreso: se ignoran, ningún presupuesto las
tiene). No importa nada de informes: los contextos no se importan (CLAUDE.md 3.2).

Lo que no cumple el contrato es `EventoNoValido`, con un motivo **sin valores**: irá a
reintentos y a la cola de fallidos.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from compartido.mes import Mes, MesInvalido
from contextos.presupuestos.aplicacion.avisar_presupuestos_superados import ResumenRecibido

FUENTE = "finanzas.informes"
TIPO = "ResumenMensualRecalculado"
# El consumidor acepta la versión actual y la anterior (CLAUDE.md 3.4): hoy solo hay la 1.
VERSIONES_ACEPTADAS = frozenset({1})
_ID_OPACO = re.compile(r"[!-~]{1,128}")
_CODIGO = re.compile(r"[A-Z][A-Z_]{0,39}")


class EventoNoValido(ValueError):
    """El evento no cumple el contrato."""


def leer_resumen(evento: Mapping[str, Any]) -> tuple[str, ResumenRecibido]:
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
    return usuario, ResumenRecibido(mes, _por_categoria(resumen.get("porCategoria")))


def _por_categoria(valor: object) -> dict[str, int]:
    if not isinstance(valor, Mapping):
        raise EventoNoValido("porCategoria no válido.")
    gastado: dict[str, int] = {}
    for categoria, centimos in valor.items():
        if not isinstance(categoria, str) or not _CODIGO.fullmatch(categoria):
            raise EventoNoValido("Categoría no válida en porCategoria.")
        if type(centimos) is not int or centimos < 1:
            raise EventoNoValido("Importe no válido en porCategoria.")
        gastado[categoria] = centimos
    return gastado
