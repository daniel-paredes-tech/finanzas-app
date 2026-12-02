"""Una migración tal como la ve el caso de uso: número, descripción y algo que ejecutar."""

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Migracion:
    """`subir` no recibe nada: la entrada ya le ha atado la tabla. Así el caso de uso
    no sabe qué base de datos hay detrás. Debe ser idempotente (ADR 0006)."""

    numero: int
    descripcion: str
    subir: Callable[[], None]
