"""Validación en el borde de `TransaccionSolicitada` v1 (ADR 0005 y 0020).

Cada mensaje de la cola es el evento de EventBridge entero. Lo que no cumple el contrato es
`SolicitudNoValida`, con un motivo **sin valores** (el concepto y el importe son datos de la
persona). Las reglas de la transacción (categoría del tipo, importe...) las valida el dominio.

El `origen` debe cuadrar con el `source`: importacion solo pide `IMPORTACION` y recurrentes
solo `RECURRENTE`. Así un contexto no puede hacerse pasar por otro.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.errores import TransaccionInvalida
from contextos.transacciones.dominio.origen import Origen

VERSIONES_ACEPTADAS = frozenset({1})
ORIGEN_DE_CADA_FUENTE = {
    "finanzas.importacion": Origen.IMPORTACION,
    "finanzas.recurrentes": Origen.RECURRENTE,
}
_ID_OPACO = re.compile(r"[!-~]{1,128}")
_CAMPOS = frozenset(
    {
        "id",
        "fecha",
        "tipo",
        "importeCentimos",
        "moneda",
        "categoria",
        "metodoPago",
        "naturalezaGasto",
        "etiquetas",
        "origen",
        "origenId",
        "nota",
    }
)


class SolicitudNoValida(ValueError):
    """El evento no cumple el contrato. Irá a reintentos y a la cola de fallidos."""


@dataclass(frozen=True, slots=True)
class SolicitudLeida:
    usuario_id: str
    id: str
    datos: DatosTransaccion
    origen: Origen
    origen_id: str
    correlation_id: str | None


def leer_solicitud(evento: Mapping[str, Any]) -> SolicitudLeida:
    origen_esperado = ORIGEN_DE_CADA_FUENTE.get(str(evento.get("source")))
    if origen_esperado is None:
        raise SolicitudNoValida("source inesperado.")
    if evento.get("detail-type") != "TransaccionSolicitada":
        raise SolicitudNoValida("detail-type inesperado.")
    detalle = evento.get("detail")
    if not isinstance(detalle, Mapping):
        raise SolicitudNoValida("Sin detail.")
    version = detalle.get("version")
    if type(version) is not int or version not in VERSIONES_ACEPTADAS:
        raise SolicitudNoValida("Versión del evento no aceptada.")
    usuario = detalle.get("usuarioId")
    if not isinstance(usuario, str) or not _ID_OPACO.fullmatch(usuario) or "#" in usuario:
        raise SolicitudNoValida("usuarioId no válido.")
    solicitud = detalle.get("solicitud")
    if not isinstance(solicitud, Mapping):
        raise SolicitudNoValida("Sin solicitud.")
    if not set(solicitud) <= _CAMPOS or solicitud.get("moneda") != "EUR":
        raise SolicitudNoValida("Campos de la solicitud no válidos.")
    if solicitud.get("origen") != origen_esperado.value:
        raise SolicitudNoValida("El origen no cuadra con el source.")
    origen_id = solicitud.get("origenId")
    id_ = solicitud.get("id")
    if not isinstance(origen_id, str) or not isinstance(id_, str):
        raise SolicitudNoValida("Faltan id u origenId.")
    try:
        datos = DatosTransaccion.desde_valores(
            fecha=solicitud.get("fecha"),
            tipo=solicitud.get("tipo"),
            importe_centimos=solicitud.get("importeCentimos"),
            categoria=solicitud.get("categoria"),
            metodo_pago=solicitud.get("metodoPago"),
            naturaleza_gasto=solicitud.get("naturalezaGasto"),
            etiquetas=solicitud.get("etiquetas"),
            nota=solicitud.get("nota"),
        )
    except TransaccionInvalida as error:
        # Solo los nombres de los campos, nunca sus valores.
        campos = ", ".join(sorted({e.campo for e in error.errores}))
        raise SolicitudNoValida(f"Datos no válidos en: {campos}.") from None
    correlacion = detalle.get("correlationId")
    return SolicitudLeida(
        usuario_id=usuario,
        id=id_,
        datos=datos,
        origen=origen_esperado,
        origen_id=origen_id,
        correlation_id=correlacion if isinstance(correlacion, str) else None,
    )
