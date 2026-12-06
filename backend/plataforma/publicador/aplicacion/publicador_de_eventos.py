"""Puerto: publicar eventos en el bus."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from plataforma.publicador.aplicacion.evento_de_dominio import EventoDeDominio

# Lo máximo que admite PutEvents en una llamada.
MAXIMO_POR_LLAMADA = 10


class PublicadorDeEventos(Protocol):
    def publicar(self, eventos: Sequence[EventoDeDominio]) -> int | None:
        """Publica como mucho `MAXIMO_POR_LLAMADA` eventos, en orden.

        Devuelve la posición (en `eventos`) del primero que no se publicó, o `None` si se
        publicaron todos. Si la llamada entera falla, lanza la excepción.
        """
        ...
