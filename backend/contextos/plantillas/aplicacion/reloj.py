"""Puerto del reloj: de dónde sacan los casos de uso la hora actual.

Se inyecta para que los tests controlen "ahora". La implementación real
(`infraestructura/reloj_sistema.py`) devuelve la hora en UTC (docs/modelo-datos.md).
"""

from datetime import datetime
from typing import Protocol


class Reloj(Protocol):
    def __call__(self) -> datetime:
        """El instante actual, en UTC."""
        ...
