"""Errores del dominio de plantillas.

Los mensajes nunca incluyen nombres, importes ni etiquetas: pueden acabar en los logs y son
datos de una persona (docs/producto.md, "Privacidad").
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ErrorDeCampo:
    """Un campo que no cumple una regla. `campo` usa los nombres del dominio
    (`importe_centimos`, `etiquetas[2]`): el borde los traduce a los de la API."""

    campo: str
    mensaje: str


class PlantillaInvalida(ValueError):
    """Uno o más campos no cumplen las reglas del dominio. Lleva todos los errores juntos."""

    def __init__(self, errores: tuple[ErrorDeCampo, ...]) -> None:
        if not errores:
            raise ValueError("PlantillaInvalida necesita al menos un error.")
        self.errores = errores
        super().__init__("; ".join(f"{e.campo}: {e.mensaje}" for e in errores))


class PlantillaNoEncontrada(LookupError):
    """No existe una plantilla con ese id para ese usuario."""


class VersionDistinta(Exception):
    """La versión esperada no es la actual (bloqueo optimista): otro cambio llegó antes."""


class PlantillaYaExiste(Exception):
    """Ya hay una plantilla con ese id."""


class LimiteDePlantillasAlcanzado(Exception):
    """El usuario ya tiene el máximo de plantillas (ADR 0012)."""


class UsoInvalido(ValueError):
    """Los datos de un uso de plantilla no cumplen las reglas (ADR 0018). Sin los ids."""
