"""Validación en el borde de `TransaccionSolicitada` v1 (ADR 0005 y 0020).

Cada mensaje de la cola es el evento de EventBridge entero. Lo que no cumple el contrato es
`SolicitudNoValida`, con un motivo **sin valores** (el concepto y el importe son datos de la
persona). Las reglas de la transacción (categoría del tipo, importe...) las valida el dominio.

El `origen` debe cuadrar con el `source`: importacion solo pide `IMPORTACION` y recurrentes
solo `RECURRENTE`. Así un contexto no puede hacerse pasar por otro. Portabilidad (ADR 0036)
pide cualquier origen, con el id y el `origenId` originales; `MANUAL` es el único sin
`origenId`. La regla de id de cada origen la aplica el caso de uso.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from compartido.ids import es_sub
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.errores import TransaccionInvalida
from contextos.transacciones.dominio.origen import Origen

VERSIONES_ACEPTADAS = frozenset({1})
FUENTE_PORTABILIDAD = "finanzas.portabilidad"
ORIGENES_DE_CADA_FUENTE: dict[str, frozenset[Origen]] = {
    "finanzas.importacion": frozenset({Origen.IMPORTACION}),
    "finanzas.recurrentes": frozenset({Origen.RECURRENTE}),
    FUENTE_PORTABILIDAD: frozenset(Origen),
}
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
    origen_id: str | None
    correlation_id: str | None
    desde_portabilidad: bool = False


def leer_solicitud(evento: Mapping[str, Any]) -> SolicitudLeida:
    fuente = str(evento.get("source"))
    origenes_admitidos = ORIGENES_DE_CADA_FUENTE.get(fuente)
    if origenes_admitidos is None:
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
    if not isinstance(usuario, str) or not es_sub(usuario):
        raise SolicitudNoValida("usuarioId no válido.")
    solicitud = detalle.get("solicitud")
    if not isinstance(solicitud, Mapping):
        raise SolicitudNoValida("Sin solicitud.")
    if not set(solicitud) <= _CAMPOS or solicitud.get("moneda") != "EUR":
        raise SolicitudNoValida("Campos de la solicitud no válidos.")
    origen = _origen(solicitud.get("origen"))
    if origen is None or origen not in origenes_admitidos:
        raise SolicitudNoValida("El origen no cuadra con el source.")
    id_ = solicitud.get("id")
    if not isinstance(id_, str):
        raise SolicitudNoValida("Falta id.")
    origen_id = _origen_id(solicitud, origen)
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
        origen=origen,
        origen_id=origen_id,
        correlation_id=correlacion if isinstance(correlacion, str) else None,
        desde_portabilidad=fuente == FUENTE_PORTABILIDAD,
    )


def _origen_id(solicitud: Mapping[str, Any], origen: Origen) -> str | None:
    """`MANUAL` nunca lleva `origenId`; los demás orígenes siempre."""
    origen_id = solicitud.get("origenId")
    if origen is Origen.MANUAL:
        if origen_id is not None:
            raise SolicitudNoValida("Una transacción manual no lleva origenId.")
        return None
    if not isinstance(origen_id, str):
        raise SolicitudNoValida("Falta origenId.")
    return origen_id


def _origen(valor: object) -> Origen | None:
    if not isinstance(valor, str):
        return None
    try:
        return Origen(valor)
    except ValueError:
        return None
