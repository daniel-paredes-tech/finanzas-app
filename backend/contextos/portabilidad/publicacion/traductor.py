"""Traduce los cambios de los ítems de portabilidad en sus eventos (plan 10; ADR 0015 y 0036).

- `Exportacion`: solo el INSERT → `ExportacionSolicitada` (solo ids).
- `ImportacionCompleta`: solo el MODIFY de BORRADOR a CONFIRMADA → `ImportacionConfirmada`
  (solo ids). Los demás MODIFY (resultados mientras está CONFIRMADA, el paso a COMPLETADA...) no
  publican nada.
- `SolicitudTransaccionPortabilidad`: solo el INSERT → `TransaccionSolicitada`, con la solicitud
  tal como se guardó (con su nota: la excepción conocida del ADR 0020, E5).

Todo lo demás, `None`. Sin E/S ni AWS: recibe diccionarios ya deserializados. Un ítem corrupto
lanza un error sin valores de la persona.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from compartido.eventos import EventoTraducido, TipoDeCambio
from compartido.ids import es_uuid_v4
from contextos.portabilidad.dominio.formato import FORMAT_VERSION_ACTUAL
from contextos.portabilidad.dominio.partes import PARTES
from contextos.portabilidad.infraestructura.esquemas import (
    EXPORTACION,
    IMPORTACION_COMPLETA,
    SOLICITUD,
    ItemDePortabilidadCorrupto,
    actualizar,
)

FUENTE = "finanzas.portabilidad"
VERSION_DE_LOS_EVENTOS = 1
_PREFIJO_PK = "USER#"


class ItemDePortabilidadNoTraducible(ValueError):
    """El ítem no tiene la forma esperada. El publicador reintenta y, al final, va a fallidos."""


def traducir(
    tipo: TipoDeCambio,
    nueva: Mapping[str, Any] | None,
    vieja: Mapping[str, Any] | None,
) -> EventoTraducido | None:
    entidad = (nueva or vieja or {}).get("tipoEntidad")
    if entidad == EXPORTACION.tipo_entidad and tipo is TipoDeCambio.INSERT:
        return _exportacion_solicitada(_actual(EXPORTACION.tipo_entidad, nueva))
    if entidad == IMPORTACION_COMPLETA.tipo_entidad and tipo is TipoDeCambio.MODIFY:
        return _importacion_confirmada(nueva, vieja)
    if entidad == SOLICITUD.tipo_entidad and tipo is TipoDeCambio.INSERT:
        return _transaccion_solicitada(_actual(SOLICITUD.tipo_entidad, nueva))
    return None


def _exportacion_solicitada(item: dict[str, Any]) -> EventoTraducido:
    return _evento(item, "ExportacionSolicitada", {"exportacion": _identificacion(item)})


def _importacion_confirmada(
    nueva: Mapping[str, Any] | None, vieja: Mapping[str, Any] | None
) -> EventoTraducido | None:
    if nueva is None or vieja is None:
        raise ItemDePortabilidadNoTraducible("Un MODIFY sin las dos imágenes.")
    actual = _actual(IMPORTACION_COMPLETA.tipo_entidad, nueva)
    anterior = _actual(IMPORTACION_COMPLETA.tipo_entidad, vieja)
    if (anterior.get("estado"), actual.get("estado")) != ("BORRADOR", "CONFIRMADA"):
        return None
    return _evento(actual, "ImportacionConfirmada", {"importacion": _identificacion(actual)})


def _transaccion_solicitada(item: dict[str, Any]) -> EventoTraducido:
    solicitud = item.get("solicitud")
    if not isinstance(solicitud, Mapping):
        raise ItemDePortabilidadNoTraducible("Solicitud sin la forma esperada.")
    return _evento(item, "TransaccionSolicitada", {"solicitud": _a_json(solicitud)})


def _actual(tipo: str, item: Mapping[str, Any] | None) -> dict[str, Any]:
    if item is None:
        raise ItemDePortabilidadNoTraducible("Falta la imagen del ítem.")
    cadenas = {c.tipo_entidad: c for c in (EXPORTACION, IMPORTACION_COMPLETA, SOLICITUD)}
    try:
        # Los upcasters llevan la imagen a la versión actual (CLAUDE.md 3.4).
        return actualizar(cadenas[tipo], item)
    except ItemDePortabilidadCorrupto as error:
        raise ItemDePortabilidadNoTraducible(str(error)) from None


def _identificacion(item: Mapping[str, Any]) -> dict[str, Any]:
    """Solo identificadores: ningún dato financiero viaja por el bus (plan 5)."""
    id_ = item.get("id")
    if not isinstance(id_, str) or not es_uuid_v4(id_):
        raise ItemDePortabilidadNoTraducible("Ítem sin un id válido.")
    return {"id": id_, "formatVersion": FORMAT_VERSION_ACTUAL, "partes": list(PARTES)}


def _evento(item: Mapping[str, Any], nombre: str, datos: dict[str, Any]) -> EventoTraducido:
    correlacion = item.get("correlationId")
    return EventoTraducido(
        fuente=FUENTE,
        nombre=nombre,
        version=VERSION_DE_LOS_EVENTOS,
        usuario_id=_usuario(item),
        datos=datos,
        correlation_id=correlacion if isinstance(correlacion, str) else None,
    )


def _usuario(item: Mapping[str, Any]) -> str:
    pk = item.get("PK")
    if not isinstance(pk, str) or not pk.startswith(_PREFIJO_PK) or len(pk) == len(_PREFIJO_PK):
        raise ItemDePortabilidadNoTraducible("PK sin usuario.")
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
        raise ItemDePortabilidadNoTraducible("Un número con decimales en la solicitud.")
    return entero
