"""Las claves del bucket de portabilidad (plan 3.3).

El nombre de cada objeto lleva su contexto: así la política IAM de cada rol solo puede tocar su
parte (FF-27). Al leer una notificación de S3 se comprueba que la clave tiene una de estas
formas, con un `sub` y un UUID v4 válidos; si no, se ignora.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum

from compartido.ids import SUB, es_sub, es_uuid_v4
from contextos.portabilidad.dominio.partes import PARTES

NOMBRE_ZIP = "mis-datos-finanzas.zip"
NOMBRE_SUBIDA = "archivo.subida.zip"
_ID = "[0-9a-f-]{36}"
_CONTEXTO = "|".join(PARTES)
_PARTE = re.compile(rf"({SUB})/exportaciones/({_ID})/({_CONTEXTO})\.parte\.json")
_SUBIDA = re.compile(rf"({SUB})/importaciones/({_ID})/archivo\.subida\.zip")
_RESULTADO = re.compile(rf"({SUB})/importaciones/({_ID})/({_CONTEXTO})\.resultado\.json")


class TipoDeObjeto(StrEnum):
    PARTE_EXPORTADA = "parte-exportada"
    SUBIDA = "subida"
    RESULTADO = "resultado"


@dataclass(frozen=True, slots=True)
class ClaveLeida:
    tipo: TipoDeObjeto
    usuario_id: str
    id: str
    contexto: str | None = None


def exportacion(usuario_id: str, id_: str) -> str:
    """El prefijo de una exportación (con la barra final)."""
    return f"{usuario_id}/exportaciones/{id_}/"


def importacion(usuario_id: str, id_: str) -> str:
    """El prefijo de una importación (con la barra final)."""
    return f"{usuario_id}/importaciones/{id_}/"


def parte_exportada(usuario_id: str, id_: str, contexto: str) -> str:
    return f"{exportacion(usuario_id, id_)}{contexto}.parte.json"


def zip_exportado(usuario_id: str, id_: str) -> str:
    return f"{exportacion(usuario_id, id_)}{NOMBRE_ZIP}"


def subida(usuario_id: str, id_: str) -> str:
    return f"{importacion(usuario_id, id_)}{NOMBRE_SUBIDA}"


def parte_importada(usuario_id: str, id_: str, contexto: str) -> str:
    return f"{importacion(usuario_id, id_)}{contexto}.import.json"


def resultado(usuario_id: str, id_: str, contexto: str) -> str:
    return f"{importacion(usuario_id, id_)}{contexto}.resultado.json"


def leer_clave(clave: str) -> ClaveLeida | None:
    """Qué objeto es, de quién y de qué exportación o importación; None si no es nuestro."""
    for tipo, patron in (
        (TipoDeObjeto.PARTE_EXPORTADA, _PARTE),
        (TipoDeObjeto.SUBIDA, _SUBIDA),
        (TipoDeObjeto.RESULTADO, _RESULTADO),
    ):
        coincidencia = patron.fullmatch(clave)
        if coincidencia is None:
            continue
        usuario, id_ = coincidencia[1], coincidencia[2]
        if not es_sub(usuario) or not es_uuid_v4(id_):
            return None
        contexto = coincidencia[3] if tipo is not TipoDeObjeto.SUBIDA else None
        return ClaveLeida(tipo, usuario, id_, contexto)
    return None
