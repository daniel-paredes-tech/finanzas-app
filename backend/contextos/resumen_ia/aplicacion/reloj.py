"""Puerto del tiempo: el instante actual (UTC). Se inyecta para que los tests controlen "ahora"."""

from datetime import datetime
from typing import Protocol


class Reloj(Protocol):
    def __call__(self) -> datetime:
        """El instante actual, en UTC."""
        ...
