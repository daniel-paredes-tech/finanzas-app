"""Los datos leídos en un ticket, ya interpretados y validados (ADR 0025).

Cada campo es opcional: falta si no se pudo leer con seguridad, y la persona lo completa en la
revisión. Son una **sugerencia**: lo que se guarda como movimiento es lo que el cliente envía a
`POST /v1/transacciones`. Se valida también al construirlo (p. ej. al leerlo de la tabla).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from compartido.texto import tiene_caracteres_prohibidos
from contextos.tickets.dominio.categoria import CategoriaGasto
from contextos.tickets.dominio.errores import ErrorDeCampo, TicketInvalido
from contextos.tickets.dominio.metodo_pago import MetodoPagoDeTicket
from contextos.tickets.dominio.total_impreso import MAX_CENTIMOS

MAX_COMERCIO = 60


@dataclass(frozen=True, slots=True)
class DatosExtraidos:
    fecha: date | None = None
    importe_centimos: int | None = None
    categoria: CategoriaGasto | None = None
    metodo_pago: MetodoPagoDeTicket | None = None
    comercio: str | None = None

    def __post_init__(self) -> None:
        errores = [
            *_errores_fecha(self.fecha),
            *_errores_importe(self.importe_centimos),
            *_errores_tipo("categoria", self.categoria, CategoriaGasto),
            *_errores_tipo("metodo_pago", self.metodo_pago, MetodoPagoDeTicket),
            *_errores_comercio(self.comercio),
        ]
        if errores:
            raise TicketInvalido(tuple(errores))


def _errores_fecha(fecha: object) -> list[ErrorDeCampo]:
    # date y no datetime: un datetime también es date, pero lleva una hora que no es del ticket.
    if fecha is None or (isinstance(fecha, date) and type(fecha) is date):
        return []
    return [ErrorDeCampo("fecha", "Debe ser una fecha sin hora.")]


def _errores_importe(importe: object) -> list[ErrorDeCampo]:
    if importe is None:
        return []
    # type() y no isinstance(): True no es un importe.
    if type(importe) is not int or not 0 < importe <= MAX_CENTIMOS:
        return [ErrorDeCampo("importe_centimos", "Debe ser un entero entre 1 y 100.000.000.")]
    return []


def _errores_tipo(campo: str, valor: object, tipo: type) -> list[ErrorDeCampo]:
    if valor is None or isinstance(valor, tipo):
        return []
    return [ErrorDeCampo(campo, "No es un valor de la lista.")]


def _errores_comercio(comercio: object) -> list[ErrorDeCampo]:
    if comercio is None:
        return []
    if (
        not isinstance(comercio, str)
        or not comercio
        or comercio != comercio.strip()
        or len(comercio) > MAX_COMERCIO
        or tiene_caracteres_prohibidos(comercio, multilinea=False)
    ):
        return [ErrorDeCampo("comercio", "De 1 a 60 caracteres, sin espacios en los extremos.")]
    return []
