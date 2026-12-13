"""Puerto: los archivos de una persona en un bucket, bajo `<sub>/` (ADR 0027).

Los buckets de tickets (`<sub>/<id>.jpg`) e importaciones (`<sub>/<id>.csv`) usan la misma
forma de clave, así que un mismo adaptador sirve para los dos.
"""

from collections.abc import Sequence
from typing import Protocol


class ArchivosDelUsuario(Protocol):
    nombre: str  # para el informe: "tickets", "importaciones"

    def claves(self, usuario_id: str) -> list[str]: ...

    def borrar(self, claves: Sequence[str]) -> None: ...
