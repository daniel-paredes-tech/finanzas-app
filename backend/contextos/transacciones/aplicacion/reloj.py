"""Puerto del reloj: de dónde sacan los casos de uso la hora actual.

Se inyecta para que los tests controlen "ahora". La implementación real devuelve la hora
en UTC (docs/modelo-datos.md).
"""

from collections.abc import Callable
from datetime import datetime

Reloj = Callable[[], datetime]
