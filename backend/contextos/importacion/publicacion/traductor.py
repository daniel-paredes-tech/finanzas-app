"""Traduce las solicitudes de transacción (`SOLICITUDTX#`, el outbox de importacion) en el evento
`TransaccionSolicitada` (ADR 0015 y 0020). Lo usa el publicador con las imágenes del stream.

Solo el `INSERT` produce el evento: una solicitud no se modifica, y su borrado (con el resto del
usuario, en la etapa 9) no pide nada. La solicitud ya se guardó con la forma del evento.

Sin E/S ni AWS: recibe diccionarios ya deserializados.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from compartido.eventos import EventoTraducido, TipoDeCambio
from contextos.importacion.infraestructura.esquemas import (
    SOLICITUD,
    ItemDeImportacionCorrupto,
    actualizar,
)

FUENTE = "finanzas.importacion"
NOMBRE = "TransaccionSolicitada"
VERSION_DE_LOS_EVENTOS = 1
_PREFIJO_PK = "USER#"


class SolicitudCorrupta(ValueError):
    """El ítem no tiene la forma esperada. El publicador reintenta y, al final, va a fallidos."""


def traducir(
    tipo: TipoDeCambio,
    nueva: Mapping[str, Any] | None,
    vieja: Mapping[str, Any] | None,
) -> EventoTraducido | None:
    if tipo is not TipoDeCambio.INSERT:
        return None
    if nueva is None:
        raise SolicitudCorrupta("Falta la imagen nueva de un INSERT.")
    try:
        # Los upcasters llevan la imagen a la versión actual (CLAUDE.md 3.4).
        nueva = actualizar(SOLICITUD, nueva)
    except ItemDeImportacionCorrupto as error:
        raise SolicitudCorrupta(str(error)) from None
    solicitud = nueva.get("solicitud")
    if not isinstance(solicitud, Mapping):
        raise SolicitudCorrupta("Solicitud sin la forma esperada.")
    correlacion = nueva.get("correlationId")
    return EventoTraducido(
        fuente=FUENTE,
        nombre=NOMBRE,
        version=VERSION_DE_LOS_EVENTOS,
        usuario_id=_usuario(nueva),
        datos={"solicitud": _a_json(solicitud)},
        correlation_id=correlacion if isinstance(correlacion, str) else None,
    )


def _usuario(item: Mapping[str, Any]) -> str:
    pk = item.get("PK")
    if not isinstance(pk, str) or not pk.startswith(_PREFIJO_PK) or len(pk) == len(_PREFIJO_PK):
        raise SolicitudCorrupta("PK sin usuario.")
    return pk.removeprefix(_PREFIJO_PK)


def _a_json(valor: Any) -> Any:
    """Los números del stream llegan como Decimal: al evento van como int (sin decimales)."""
    if isinstance(valor, Mapping):
        return {str(k): _a_json(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_a_json(v) for v in valor]
    if isinstance(valor, bool) or valor is None or isinstance(valor, str):
        return valor
    entero = int(valor)
    if entero != valor:
        raise SolicitudCorrupta("Un número con decimales en la solicitud.")
    return entero
