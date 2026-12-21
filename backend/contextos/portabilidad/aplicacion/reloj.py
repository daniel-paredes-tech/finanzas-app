"""Puerto: la hora actual (UTC). En los tests, un reloj fijo."""

from collections.abc import Callable
from datetime import datetime

Reloj = Callable[[], datetime]
