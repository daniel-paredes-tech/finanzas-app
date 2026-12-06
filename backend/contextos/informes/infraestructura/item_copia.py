"""Traducción entre `Movimiento` y su copia `INFTX#` en `finanzas-datos` (ADR 0017).

Formato (schemaVersion 1):
    PK = USER#<usuario>, SK = INFTX#<YYYY-MM>#<id>
    tipoEntidad = CopiaTransaccion, schemaVersion, creadoEn, actualizadoEn, versionTx
    copia viva: fecha, tipo, importeCentimos, categoria, metodoPago, naturalezaGasto (gastos)
    lápida: eliminada = true y expiraEn (segundos desde epoch, TTL), sin importes ni categoría

Sin E/S: diccionarios ya deserializados.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from compartido.enteros import a_entero
from compartido.mes import Mes
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.informes.dominio.movimiento import Movimiento, Naturaleza, TipoMovimiento
from contextos.informes.infraestructura.instantes import a_texto

TIPO_ENTIDAD = "CopiaTransaccion"
# Al cambiar la forma: subir version_actual, añadir el paso y su test.
CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=1, pasos={})


class CopiaCorrupta(Exception):
    """La copia guardada no se puede leer. El mensaje no lleva valores del ítem."""


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def prefijo_sk_del_mes(mes: Mes) -> str:
    return f"INFTX#{mes}#"


def sk(mes: Mes, id_: str) -> str:
    return f"{prefijo_sk_del_mes(mes)}{id_}"


def _comunes(usuario_id: str, movimiento: Movimiento, ahora: datetime) -> dict[str, Any]:
    instante = a_texto(ahora)
    return {
        "PK": pk(usuario_id),
        "SK": sk(movimiento.mes, movimiento.id),
        "tipoEntidad": TIPO_ENTIDAD,
        "schemaVersion": CADENA.version_actual,
        "creadoEn": instante,
        "actualizadoEn": instante,
        "versionTx": movimiento.version,
    }


def a_item(usuario_id: str, movimiento: Movimiento, ahora: datetime) -> dict[str, Any]:
    item = _comunes(usuario_id, movimiento, ahora) | {
        "fecha": movimiento.fecha.isoformat(),
        "tipo": movimiento.tipo.value,
        "importeCentimos": movimiento.importe_centimos,
        "categoria": movimiento.categoria,
        "metodoPago": movimiento.metodo_pago,
    }
    if movimiento.naturaleza is not None:
        item["naturalezaGasto"] = movimiento.naturaleza.value
    return item


def a_lapida(
    usuario_id: str, movimiento: Movimiento, ahora: datetime, expira_en: datetime
) -> dict[str, Any]:
    """Solo la clave y la versión: una lápida no guarda importes que ya no hacen falta."""
    return _comunes(usuario_id, movimiento, ahora) | {
        "eliminada": True,
        "expiraEn": int(expira_en.timestamp()),
    }


def desde_item(item: dict[str, Any]) -> Movimiento | None:
    """La copia como `Movimiento`, o `None` si es una lápida."""
    try:
        actual = CADENA.actualizar(item)
        if actual.get("eliminada") is True:
            return None
        naturaleza = actual.get("naturalezaGasto")
        movimiento = Movimiento(
            id=str(actual["SK"]).rsplit("#", 1)[1],
            fecha=date.fromisoformat(actual["fecha"]),
            version=a_entero(actual["versionTx"], "versionTx"),
            tipo=TipoMovimiento(actual["tipo"]),
            importe_centimos=a_entero(actual["importeCentimos"], "importeCentimos"),
            categoria=actual["categoria"],
            metodo_pago=actual["metodoPago"],
            naturaleza=None if naturaleza is None else Naturaleza(naturaleza),
        )
        if actual["SK"] != sk(movimiento.mes, movimiento.id):
            raise ValueError("La SK no coincide con la fecha y el id.")
        return movimiento
    except (KeyError, TypeError, ValueError, ErrorDeUpcasters) as error:
        # Solo el tipo de error: los valores pueden ser importes (como en transacciones).
        raise CopiaCorrupta(f"Copia no válida ({type(error).__name__}).") from None
