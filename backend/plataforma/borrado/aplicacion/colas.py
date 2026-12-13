"""Puerto: las colas de fallidos del proyecto (ADR 0016 y 0027).

Pueden guardar eventos con datos de la persona hasta 4 días y no se pueden buscar por usuario:
el borrado avisa si alguna tiene mensajes (docs/producto.md, "Privacidad").
"""

from typing import Protocol


class ColasDeFallidos(Protocol):
    def con_mensajes(self) -> dict[str, int]:
        """Nombre de cada cola de fallidos con mensajes y cuántos tiene (aproximado)."""
        ...
