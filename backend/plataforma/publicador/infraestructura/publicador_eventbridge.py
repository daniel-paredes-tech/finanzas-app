"""Adaptador: publica los eventos en el bus de EventBridge con `PutEvents`.

`PutEvents` puede fallar **en parte**: responde 200 con `FailedEntryCount > 0` y un `ErrorCode`
en las entradas rechazadas (p. ej. por *throttling*). Las respuestas vienen en el mismo orden
que las entradas, así que la primera con `ErrorCode` es el primer evento no publicado.

Nunca se registra el `Detail`: lleva importes y categorías de una persona.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import TYPE_CHECKING

from plataforma.publicador.aplicacion.evento_de_dominio import EventoDeDominio
from plataforma.publicador.aplicacion.publicador_de_eventos import MAXIMO_POR_LLAMADA

if TYPE_CHECKING:
    # Solo para mypy: boto3-stubs es de desarrollo y no existe en el runtime de Lambda.
    from mypy_boto3_events.client import EventBridgeClient
    from mypy_boto3_events.type_defs import PutEventsRequestEntryTypeDef


class PublicadorEventBridge:
    def __init__(self, cliente: EventBridgeClient, nombre_bus: str) -> None:
        self._cliente = cliente
        self._bus = nombre_bus

    def publicar(self, eventos: Sequence[EventoDeDominio]) -> int | None:
        if not eventos:
            return None
        if len(eventos) > MAXIMO_POR_LLAMADA:
            raise ValueError(f"PutEvents admite como mucho {MAXIMO_POR_LLAMADA} eventos.")
        entradas: list[PutEventsRequestEntryTypeDef] = [
            {
                "EventBusName": self._bus,
                "Source": evento.fuente,
                "DetailType": evento.nombre,
                # ensure_ascii=False: las etiquetas con tildes o ñ ocupan menos y se leen igual.
                "Detail": json.dumps(evento.detalle, ensure_ascii=False, separators=(",", ":")),
            }
            for evento in eventos
        ]
        respuesta = self._cliente.put_events(Entries=entradas)
        if respuesta.get("FailedEntryCount", 0) == 0:
            return None
        for posicion, resultado in enumerate(respuesta["Entries"]):
            if "ErrorCode" in resultado:
                return posicion
        # FailedEntryCount > 0 sin ninguna entrada marcada: no se sabe cuál falló. Lo seguro es
        # reintentar todas (repetir un evento es inofensivo; perderlo, no).
        return 0
