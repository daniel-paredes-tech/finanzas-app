"""Dónde se guarda la foto de un ticket: `<sub>/<idTicket>.jpg` (ADR 0024).

La presigned POST fija esta clave exacta: nadie puede subir una foto a la carpeta de otro. Al
leer el evento de S3 se comprueba que la clave tiene esta forma; si no, se ignora. La clave
nunca llega a Bedrock: lleva el `sub` de la persona.
"""

from __future__ import annotations

import re

from compartido.ids import SUB, es_uuid_v4

_CLAVE = re.compile(rf"({SUB})/([0-9a-f-]{{36}})\.jpg")


def clave_de_la_foto(usuario_id: str, id_ticket: str) -> str:
    return f"{usuario_id}/{id_ticket}.jpg"


def leer_clave(clave: str) -> tuple[str, str] | None:
    """(usuario, id del ticket) si la clave tiene la forma esperada; si no, None."""
    coincidencia = _CLAVE.fullmatch(clave)
    if coincidencia is None:
        return None
    usuario, id_ticket = coincidencia.groups()
    if "/" in usuario or "#" in usuario or not es_uuid_v4(id_ticket):
        return None
    return usuario, id_ticket
