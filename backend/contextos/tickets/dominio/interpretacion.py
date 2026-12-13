"""De la lectura en bruto de la IA a los datos que ve la persona (ADR 0025).

La IA extrae y el código interpreta. Cada dato dudoso queda vacío sin tocar los demás: nunca
se inventa. Una foto que la IA no pudo leer no tiene datos (`None`) y el ticket queda FALLIDO.
"""

from datetime import date

from compartido.texto import tiene_caracteres_prohibidos
from contextos.tickets.dominio.categoria import CategoriaGasto
from contextos.tickets.dominio.datos_extraidos import MAX_COMERCIO, DatosExtraidos
from contextos.tickets.dominio.fecha_impresa import interpretar_fecha
from contextos.tickets.dominio.lectura import LecturaDeTicket
from contextos.tickets.dominio.metodo_pago import MetodoPagoDeTicket
from contextos.tickets.dominio.total_impreso import interpretar_total


def interpretar(lectura: LecturaDeTicket, hoy: date) -> DatosExtraidos | None:
    if not lectura.legible:
        return None
    return DatosExtraidos(
        fecha=interpretar_fecha(lectura.fecha_impresa, hoy),
        importe_centimos=interpretar_total(lectura.total_impreso),
        categoria=_de_la_lista(CategoriaGasto, lectura.categoria),
        metodo_pago=_de_la_lista(MetodoPagoDeTicket, lectura.metodo_pago),
        comercio=_comercio(lectura.comercio),
    )


def _de_la_lista[T: (CategoriaGasto, MetodoPagoDeTicket)](
    lista: type[T], texto: str | None
) -> T | None:
    if texto is None:
        return None
    try:
        return lista(texto)
    except ValueError:
        return None


def _comercio(texto: str | None) -> str | None:
    if texto is None:
        return None
    # split() sin argumentos parte por cualquier espacio, también saltos de línea y tabuladores.
    limpio = " ".join(texto.split())[:MAX_COMERCIO].rstrip()
    if not limpio or tiene_caracteres_prohibidos(limpio, multilinea=False):
        return None
    return limpio
