"""Lo que la IA ha leído en la foto, en bruto y sin interpretar (ADR 0025).

Es lo que devuelve el puerto `ExtractorDeTickets`: textos tal como están impresos. El adaptador
solo comprueba que la respuesta cumple el esquema de contratos/ia/; qué significa cada texto lo
decide el dominio (`interpretacion.py`), que no depende de qué modelo haya detrás.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class LecturaDeTicket:
    legible: bool
    fecha_impresa: str | None = None
    total_impreso: str | None = None
    comercio: str | None = None
    categoria: str | None = None
    metodo_pago: str | None = None
