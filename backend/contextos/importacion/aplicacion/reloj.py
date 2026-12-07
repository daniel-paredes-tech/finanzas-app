"""Puerto del reloj: se inyecta para controlar "ahora" en los tests."""

from datetime import datetime
from typing import Protocol


class Reloj(Protocol):
    def __call__(self) -> datetime:
        """El instante actual, en UTC."""
        ...
