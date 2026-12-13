"""Dónde se guarda el CSV de una importación: `<sub>/<idImportacion>.csv` (ADR 0020).

La presigned POST fija esta clave exacta: nadie puede subir un archivo a la carpeta de otro. Al
leer el evento de S3 se comprueba que la clave tiene esta forma; si no, se ignora.
"""

from __future__ import annotations

import re

from compartido.ids import SUB, es_uuid_v4

_CLAVE = re.compile(rf"({SUB})/([0-9a-f-]{{36}})\.csv")


def clave_del_archivo(usuario_id: str, id_importacion: str) -> str:
    return f"{usuario_id}/{id_importacion}.csv"


def leer_clave(clave: str) -> tuple[str, str] | None:
    """(usuario, id de la importación) si la clave tiene la forma esperada; si no, None."""
    coincidencia = _CLAVE.fullmatch(clave)
    if coincidencia is None:
        return None
    usuario, id_importacion = coincidencia.groups()
    if "/" in usuario or "#" in usuario or not es_uuid_v4(id_importacion):
        return None
    return usuario, id_importacion
