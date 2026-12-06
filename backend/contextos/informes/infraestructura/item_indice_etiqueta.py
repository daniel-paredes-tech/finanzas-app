"""Traducción entre las entradas del índice de etiquetas y sus ítems `TAG#` (ADR 0017).

Formato (schemaVersion 1):
    PK = USER#<usuario>, SK = TAG#<etiqueta>#<YYYY-MM-DD>#<id>
    tipoEntidad = IndiceEtiqueta, schemaVersion, creadoEn, actualizadoEn, versionTx
    entrada viva: tipo, importeCentimos
    lápida: eliminada = true y expiraEn (TTL), sin importe ni tipo

La etiqueta, la fecha y el id solo están en la SK: no se repiten en atributos.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from compartido.enteros import a_entero
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.informes.aplicacion.repositorio_indice_etiquetas import EntradaDeEtiqueta
from contextos.informes.dominio.etiqueta import validar_etiqueta
from contextos.informes.dominio.movimiento import Movimiento, TipoMovimiento
from contextos.informes.infraestructura.instantes import a_texto

TIPO_ENTIDAD = "IndiceEtiqueta"
CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=1, pasos={})


class EntradaCorrupta(Exception):
    """La entrada del índice no se puede leer. El mensaje no lleva valores del ítem."""


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def prefijo_sk(etiqueta: str) -> str:
    return f"TAG#{validar_etiqueta(etiqueta)}#"


def sk(etiqueta: str, fecha: date, id_: str) -> str:
    return f"{prefijo_sk(etiqueta)}{fecha.isoformat()}#{id_}"


def _comunes(
    usuario_id: str, etiqueta: str, movimiento: Movimiento, version: int, ahora: datetime
) -> dict[str, Any]:
    instante = a_texto(ahora)
    return {
        "PK": pk(usuario_id),
        "SK": sk(etiqueta, movimiento.fecha, movimiento.id),
        "tipoEntidad": TIPO_ENTIDAD,
        "schemaVersion": CADENA.version_actual,
        "creadoEn": instante,
        "actualizadoEn": instante,
        "versionTx": version,
    }


def a_item(
    usuario_id: str, etiqueta: str, movimiento: Movimiento, ahora: datetime
) -> dict[str, Any]:
    return _comunes(usuario_id, etiqueta, movimiento, movimiento.version, ahora) | {
        "tipo": movimiento.tipo.value,
        "importeCentimos": movimiento.importe_centimos,
    }


def a_lapida(
    usuario_id: str,
    etiqueta: str,
    movimiento: Movimiento,
    version: int,
    ahora: datetime,
    expira_en: datetime,
) -> dict[str, Any]:
    return _comunes(usuario_id, etiqueta, movimiento, version, ahora) | {
        "eliminada": True,
        "expiraEn": int(expira_en.timestamp()),
    }


def desde_item(item: dict[str, Any]) -> EntradaDeEtiqueta | None:
    """La entrada, o `None` si es una lápida."""
    try:
        actual = CADENA.actualizar(item)
        if actual.get("eliminada") is True:
            return None
        prefijo, etiqueta, fecha, id_ = str(actual["SK"]).split("#")
        if prefijo != "TAG":
            raise ValueError("SK de otro tipo.")
        return EntradaDeEtiqueta(
            etiqueta=validar_etiqueta(etiqueta),
            fecha=date.fromisoformat(fecha),
            id=id_,
            version=a_entero(actual["versionTx"], "versionTx"),
            tipo=TipoMovimiento(actual["tipo"]),
            importe_centimos=a_entero(actual["importeCentimos"], "importeCentimos"),
        )
    except (KeyError, TypeError, ValueError, ErrorDeUpcasters) as error:
        raise EntradaCorrupta(f"Entrada del índice no válida ({type(error).__name__}).") from None
