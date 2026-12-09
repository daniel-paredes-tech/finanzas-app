"""Errores del dominio de tickets.

Los mensajes nunca incluyen importes, comercios ni fechas de un ticket: pueden acabar en los
logs y son datos de una persona (docs/producto.md, "Privacidad").
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ErrorDeCampo:
    """Un campo que no cumple una regla, con el nombre del dominio (el borde lo traduce)."""

    campo: str
    mensaje: str


class TicketInvalido(ValueError):
    """Uno o más campos no cumplen las reglas del dominio. Lleva todos los errores juntos."""

    def __init__(self, errores: tuple[ErrorDeCampo, ...]) -> None:
        if not errores:
            raise ValueError("TicketInvalido necesita al menos un error.")
        self.errores = errores
        super().__init__("; ".join(f"{e.campo}: {e.mensaje}" for e in errores))


class TicketNoEncontrado(LookupError):
    """No existe un ticket con ese id para ese usuario."""


class TicketYaExiste(Exception):
    """Ya hay un ticket con ese id."""


class VersionDistinta(Exception):
    """La versión esperada no es la actual (bloqueo optimista): otro cambio llegó antes."""


class TransicionNoPermitida(Exception):
    """El estado actual del ticket no admite ese cambio (p. ej. leer uno ya confirmado)."""

    def __init__(self, estado: str, accion: str) -> None:
        super().__init__(f"Un ticket en {estado} no admite '{accion}'.")
        self.estado = estado
        self.accion = accion


class CupoDeFotosAgotado(Exception):
    """La persona ya ha subido hoy el máximo de fotos (ADR 0024)."""

    def __init__(self, reintentar_en_segundos: int) -> None:
        super().__init__("Cupo diario de fotos agotado.")
        self.reintentar_en_segundos = reintentar_en_segundos
