"""Puerto: quien lee la foto de un ticket (Bedrock en producción, ADR 0025).

El dominio no sabe qué IA hay detrás: cambiar de modelo o de proveedor es escribir otro
adaptador (CLAUDE.md 3.3). Al extractor solo le llega la imagen: ni el usuario, ni la clave de
S3, ni el id del ticket (docs/producto.md, "Privacidad").
"""

from typing import Protocol

from contextos.tickets.dominio.lectura import LecturaDeTicket


class LecturaImposible(Exception):
    """La IA respondió, pero no con una lectura válida (no cumple el esquema, se negó...).

    Repetir daría lo mismo: el ticket queda FALLIDO. Un fallo pasajero (límite de peticiones,
    red, servicio caído) **no** es esto: se deja propagar para que la cola lo reintente.
    El mensaje no debe incluir nada de la respuesta: podría llevar datos del ticket.
    """


class ExtractorDeTickets(Protocol):
    def leer(self, foto: bytes) -> LecturaDeTicket:
        """Lo que pone en la foto, en bruto. Lanza `LecturaImposible`."""
        ...
