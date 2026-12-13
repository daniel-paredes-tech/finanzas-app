"""Puerto: los ítems `PK = USER#<sub>` de una persona en `finanzas-datos` (ADR 0027).

Es la excepción a "solo el dueño escribe sus ítems", como las migraciones: el borrado es una
operación de la plataforma que borra los ítems de **todos** los contextos de una persona.
"""

from collections.abc import Sequence
from typing import Protocol


class DatosDelUsuario(Protocol):
    def claves(self, usuario_id: str) -> list[str]:
        """Las SK de sus ítems."""
        ...

    def borrar(self, usuario_id: str, claves: Sequence[str]) -> None: ...
