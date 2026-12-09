"""Errores del dominio de recurrentes.

Los mensajes nunca incluyen nombres ni importes: pueden acabar en los logs y son datos de una
persona (docs/producto.md, "Privacidad").
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ErrorDeCampo:
    """Un campo que no cumple una regla, con el nombre del dominio (el borde lo traduce)."""

    campo: str
    mensaje: str


class RecurrenteInvalido(ValueError):
    """Uno o más campos no cumplen las reglas del dominio. Lleva todos los errores juntos."""

    def __init__(self, errores: tuple[ErrorDeCampo, ...]) -> None:
        if not errores:
            raise ValueError("RecurrenteInvalido necesita al menos un error.")
        self.errores = errores
        super().__init__("; ".join(f"{e.campo}: {e.mensaje}" for e in errores))


class RecurrenteNoEncontrado(LookupError):
    """No existe un recurrente con ese id para ese usuario."""


class RecurrenteYaExiste(Exception):
    """Ya hay un recurrente con ese id."""


class VersionDistinta(Exception):
    """La versión esperada no es la actual (bloqueo optimista): otro cambio llegó antes."""


class LimiteDeRecurrentesAlcanzado(Exception):
    """El usuario ya tiene el máximo de recurrentes (ADR 0023)."""
