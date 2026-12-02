"""Puerto: dónde se apunta qué migraciones están aplicadas."""

from typing import Protocol


class RegistroDeMigraciones(Protocol):
    def aplicadas(self) -> set[int]:
        """Números de las migraciones ya registradas. Debe ver las escrituras recientes."""
        ...

    def registrar(self, numero: int, descripcion: str) -> bool:
        """Apunta la migración como aplicada.

        Devuelve False si ya estaba registrada (otra ejecución llegó antes): no es un error.
        """
        ...
