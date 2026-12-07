"""Traduce los cambios de los ítems `TX#` en eventos de dominio (ADR 0015, docs/eventos.md).

Lo usa el publicador de eventos (`plataforma/publicador`) con las imágenes del stream. El formato
del ítem y sus upcasters son de este contexto: el ítem pasa por `desde_item`, así que un ítem en
una versión antigua sale en el formato actual del evento, y uno corrupto o de una versión futura
lanza `ItemDeTransaccionCorrupto` (el publicador reintenta y, al final, lo lleva a fallidos).

Sin E/S ni AWS: recibe diccionarios ya deserializados.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from compartido.eventos import EventoTraducido, TipoDeCambio
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.item_transaccion import (
    ItemDeTransaccionCorrupto,
    desde_item,
)

FUENTE = "finanzas.transacciones"
VERSION_DE_LOS_EVENTOS = 1
_PREFIJO_PK = "USER#"
_FORMATO_INSTANTE = "%Y-%m-%dT%H:%M:%SZ"


def traducir(
    tipo: TipoDeCambio,
    nueva: Mapping[str, Any] | None,
    vieja: Mapping[str, Any] | None,
) -> EventoTraducido:
    """INSERT → TransaccionRegistrada, MODIFY → TransaccionModificada y REMOVE →
    TransaccionEliminada.

    Un cambio de fecha llega como REMOVE + INSERT (ADR 0002), así que no necesita nada especial.
    """
    match tipo:
        case TipoDeCambio.INSERT:
            item = _exigir(nueva)
            transaccion = _leer(item)
            return _evento(
                "TransaccionRegistrada",
                item,
                {"transaccion": a_datos(transaccion)},
                ocurrido_en=_instante(transaccion.actualizado_en),
            )
        case TipoDeCambio.MODIFY:
            item = _exigir(nueva)
            antes, despues = _leer(_exigir(vieja)), _leer(item)
            # La fecha y el id forman la SK: un MODIFY no puede cambiarlos. Si no coinciden, el
            # stream o el ítem están mal, y un evento así confundiría a los consumidores.
            if (antes.id, antes.datos.fecha) != (despues.id, despues.datos.fecha):
                raise ItemDeTransaccionCorrupto("MODIFY con otra fecha u otro id.")
            return _evento(
                "TransaccionModificada",
                item,
                {"antes": a_datos(antes), "despues": a_datos(despues)},
                ocurrido_en=_instante(despues.actualizado_en),
            )
        case TipoDeCambio.REMOVE:
            # Sin hora propia: el borrado no escribe nada. La pone el publicador (la del stream).
            item = _exigir(vieja)
            return _evento("TransaccionEliminada", item, {"transaccion": a_datos(_leer(item))})


def a_datos(transaccion: Transaccion) -> dict[str, Any]:
    """La transacción tal como viaja (`comun.v1.json#/$defs/Transaccion`): sin `nota` (lo mínimo,
    docs/producto.md, "Privacidad") ni fechas técnicas."""
    datos = transaccion.datos
    resultado: dict[str, Any] = {
        "id": transaccion.id,
        "fecha": datos.fecha.isoformat(),
        "version": transaccion.version,
        "tipo": datos.tipo.value,
        "importeCentimos": datos.importe.centimos,
        "moneda": datos.importe.moneda,
        "categoria": datos.categoria.value,
        "metodoPago": datos.metodo_pago.value,
        "etiquetas": list(datos.etiquetas),
        "origen": transaccion.origen.value,
    }
    if datos.naturaleza_gasto is not None:
        resultado["naturalezaGasto"] = datos.naturaleza_gasto.value
    if transaccion.origen_id is not None:
        resultado["origenId"] = transaccion.origen_id
    return resultado


def _evento(
    nombre: str,
    item: Mapping[str, Any],
    datos: dict[str, Any],
    ocurrido_en: str | None = None,
) -> EventoTraducido:
    correlation_id = item.get("correlationId")
    return EventoTraducido(
        fuente=FUENTE,
        nombre=nombre,
        version=VERSION_DE_LOS_EVENTOS,
        usuario_id=_usuario(item),
        datos=datos,
        correlation_id=correlation_id if isinstance(correlation_id, str) else None,
        ocurrido_en=ocurrido_en,
    )


def _leer(item: Mapping[str, Any]) -> Transaccion:
    return desde_item(dict(item))


def _exigir(imagen: Mapping[str, Any] | None) -> Mapping[str, Any]:
    if imagen is None:
        raise ItemDeTransaccionCorrupto("Falta la imagen del ítem en el registro del stream.")
    return imagen


def _usuario(item: Mapping[str, Any]) -> str:
    pk = item.get("PK")
    if not isinstance(pk, str) or not pk.startswith(_PREFIJO_PK) or pk == _PREFIJO_PK:
        raise ItemDeTransaccionCorrupto("PK sin usuario.")
    return pk.removeprefix(_PREFIJO_PK)


def _instante(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime(_FORMATO_INSTANTE)
