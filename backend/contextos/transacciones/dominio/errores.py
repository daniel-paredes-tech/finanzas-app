"""Errores del dominio de transacciones.

Los mensajes nunca incluyen importes, notas ni etiquetas: pueden acabar en los logs y son
datos financieros de una persona (docs/producto.md, "Privacidad").
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ErrorDeCampo:
    """Un campo que no cumple una regla. `campo` usa los nombres del dominio
    (`importe_centimos`, `etiquetas[2]`): el borde los traduce a los de la API."""

    campo: str
    mensaje: str


class TransaccionInvalida(ValueError):
    """Uno o más campos no cumplen las reglas del dominio. Lleva todos los errores juntos."""

    def __init__(self, errores: tuple[ErrorDeCampo, ...]) -> None:
        if not errores:
            raise ValueError("TransaccionInvalida necesita al menos un error.")
        self.errores = errores
        super().__init__("; ".join(f"{e.campo}: {e.mensaje}" for e in errores))


class TransaccionNoEncontrada(LookupError):
    """No existe una transacción con esa fecha e id para ese usuario."""


class VersionDistinta(Exception):
    """La versión esperada no es la actual (bloqueo optimista): otro cambio llegó antes."""


class TransaccionYaExiste(Exception):
    """Ya hay una transacción con ese id (o con su ruta nueva, al moverla)."""
