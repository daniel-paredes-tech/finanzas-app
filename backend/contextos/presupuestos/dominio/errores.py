"""Errores del dominio de presupuestos.

Los mensajes nunca incluyen importes: pueden acabar en los logs y son datos de una persona
(docs/producto.md, "Privacidad").
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ErrorDeCampo:
    """Un campo que no cumple una regla, con el nombre del dominio (el borde lo traduce)."""

    campo: str
    mensaje: str


class PresupuestoInvalido(ValueError):
    """Uno o más campos no cumplen las reglas del dominio. Lleva todos los errores juntos."""

    def __init__(self, errores: tuple[ErrorDeCampo, ...]) -> None:
        if not errores:
            raise ValueError("PresupuestoInvalido necesita al menos un error.")
        self.errores = errores
        super().__init__("; ".join(f"{e.campo}: {e.mensaje}" for e in errores))


class PresupuestoNoEncontrado(LookupError):
    """No hay presupuesto de esa categoría para ese usuario."""


class PresupuestoYaExiste(Exception):
    """Ya hay un presupuesto de esa categoría (crear con `If-None-Match: *` da 412)."""


class VersionDistinta(Exception):
    """La versión esperada no es la actual (bloqueo optimista): otro cambio llegó antes."""
