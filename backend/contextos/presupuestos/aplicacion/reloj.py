"""Puertos del tiempo: el instante actual (UTC) y el mes actual en la zona de la app.

Se inyectan para que los tests controlen "ahora". Las implementaciones reales están en
`infraestructura/reloj_sistema.py`.
"""

from datetime import datetime
from typing import Protocol

from compartido.mes import Mes


class Reloj(Protocol):
    def __call__(self) -> datetime:
        """El instante actual, en UTC."""
        ...


class MesActual(Protocol):
    def __call__(self) -> Mes:
        """El mes de hoy en la zona horaria de la app (Europe/Madrid, decisión D5)."""
        ...
