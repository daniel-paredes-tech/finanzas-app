"""Los datos de entrada de la API de portabilidad, validados en el borde (ADR 0036)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from compartido.ids import es_uuid_v4
from compartido.peticion_http import PeticionInvalida, comprobar_campos

_ID_MAL = "Debe ser un UUID v4 en minúsculas."


def id_de_cuerpo(cuerpo: Mapping[str, Any]) -> str:
    comprobar_campos(cuerpo, frozenset({"id"}), frozenset())
    id_ = cuerpo["id"]
    if not isinstance(id_, str) or not es_uuid_v4(id_):
        raise PeticionInvalida(("id", _ID_MAL))
    return id_


def id_de_ruta(texto: str) -> str:
    if not es_uuid_v4(texto):
        raise PeticionInvalida(("id", _ID_MAL))
    return texto
