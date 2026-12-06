"""Puerto del reloj (como en los demás contextos): se inyecta para controlar "ahora" en tests."""

from datetime import datetime
from typing import Protocol


class Reloj(Protocol):
    def __call__(self) -> datetime:
        """El instante actual, en UTC."""
        ...
