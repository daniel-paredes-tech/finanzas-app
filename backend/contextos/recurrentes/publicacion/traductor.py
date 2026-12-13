"""Traduce la marca del mes de un recurrente (`REC#`) en `TransaccionSolicitada` (ADR 0005,
0015 y 0023). Lo usa el publicador con las imágenes del stream.

Solo un `MODIFY` en el que **cambia** `ultimoMesGenerado` pide una transacción: es la marca que
escribe el ejecutor. El alta (sin marca), las ediciones de la persona (que conservan la marca) y
el borrado no piden nada.

La solicitud sale de la imagen nueva, ya pasada por los upcasters y validada como Recurrente:
- `id` = `REC-<idRecurrente>-<YYYY-MM>` (determinista: transacciones la crea una sola vez,
  guarda `TXID#`, ADR 0020);
- `fecha` = `fechaGenerada` (la del mes, ya ajustada a los meses cortos);
- `nota` = el `nombre` del recurrente y `etiquetas` = las del recurrente (mantenimiento 02);
- `origen` = `RECURRENTE` y `origenId` = el id del recurrente.

Sin E/S ni AWS: recibe diccionarios ya deserializados.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from compartido.eventos import EventoTraducido, TipoDeCambio
from compartido.upcasters import ErrorDeUpcasters
from contextos.recurrentes.dominio.calendario import id_de_transaccion
from contextos.recurrentes.dominio.datos_recurrente import MONEDA
from contextos.recurrentes.infraestructura.item_recurrente import (
    CADENA,
    ItemDeRecurrenteCorrupto,
    desde_item,
)

FUENTE = "finanzas.recurrentes"
NOMBRE = "TransaccionSolicitada"
VERSION_DE_LOS_EVENTOS = 1
_PREFIJO_PK = "USER#"


class RecurrenteCorrupto(ValueError):
    """El ítem no tiene la forma esperada. El publicador reintenta y, al final, va a fallidos."""


def traducir(
    tipo: TipoDeCambio,
    nueva: Mapping[str, Any] | None,
    vieja: Mapping[str, Any] | None,
) -> EventoTraducido | None:
    if tipo is not TipoDeCambio.MODIFY:
        return None
    if nueva is None or vieja is None:
        raise RecurrenteCorrupto("Un MODIFY sin las dos imágenes.")
    mes_nuevo = _mes_generado(nueva)
    if mes_nuevo is None or mes_nuevo == _mes_generado(vieja):
        return None
    try:
        recurrente = desde_item(dict(nueva))
    except ItemDeRecurrenteCorrupto as error:
        raise RecurrenteCorrupto(str(error)) from None
    assert recurrente.ultimo_mes_generado is not None  # lo garantiza _mes_generado
    assert recurrente.ultima_fecha_generada is not None  # va siempre con el mes
    datos = recurrente.datos
    solicitud: dict[str, Any] = {
        "id": id_de_transaccion(recurrente.id, recurrente.ultimo_mes_generado),
        "fecha": recurrente.ultima_fecha_generada.isoformat(),
        "tipo": datos.tipo.value,
        "importeCentimos": datos.importe_centimos,
        "moneda": MONEDA,
        "categoria": datos.categoria.value,
        "metodoPago": datos.metodo_pago.value,
        "etiquetas": list(datos.etiquetas),
        "nota": datos.nombre,
        "origen": "RECURRENTE",
        "origenId": recurrente.id,
    }
    if datos.naturaleza_gasto is not None:
        solicitud["naturalezaGasto"] = datos.naturaleza_gasto.value
    correlacion = nueva.get("correlationId")
    return EventoTraducido(
        fuente=FUENTE,
        nombre=NOMBRE,
        version=VERSION_DE_LOS_EVENTOS,
        usuario_id=_usuario(nueva),
        datos={"solicitud": solicitud},
        correlation_id=correlacion if isinstance(correlacion, str) else None,
    )


def _mes_generado(imagen: Mapping[str, Any]) -> str | None:
    """`ultimoMesGenerado` de una imagen en la versión actual del esquema, o None."""
    try:
        actual = CADENA.actualizar(imagen)
    except ErrorDeUpcasters as error:
        raise RecurrenteCorrupto(f"Esquema no válido ({type(error).__name__}).") from None
    valor = actual.get("ultimoMesGenerado")
    if valor is not None and not isinstance(valor, str):
        raise RecurrenteCorrupto("ultimoMesGenerado no es un texto.")
    return valor


def _usuario(item: Mapping[str, Any]) -> str:
    valor = item.get("PK")
    if (
        not isinstance(valor, str)
        or not valor.startswith(_PREFIJO_PK)
        or len(valor) == len(_PREFIJO_PK)
    ):
        raise RecurrenteCorrupto("PK sin usuario.")
    return valor.removeprefix(_PREFIJO_PK)
