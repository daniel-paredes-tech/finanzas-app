"""Puerto: las marcas de uso y los contadores de las plantillas (ADR 0018).

- Marca `USOPLANTILLA#<plantilla>#<tx>` con `versionTx`: escritura condicional, de modo que un
  evento repetido o atrasado no cambia nada (no es un error).
- Contador `CONTEOUSOS#<plantilla>`: se recalcula contando las marcas vivas y se guarda con
  bloqueo optimista.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from contextos.plantillas.dominio.uso import UsoDePlantilla


class ConteoCambiado(Exception):
    """Otro recálculo escribió el contador entre la lectura y la escritura."""


@dataclass(frozen=True, slots=True)
class ConteoGuardado:
    usos: int
    version: int


class RepositorioDeUsos(Protocol):
    def registrar_uso(self, usuario_id: str, uso: UsoDePlantilla, ahora: datetime) -> None:
        """Escribe la marca viva, salvo que haya otra (viva o lápida) de una `versionTx` igual o
        mayor."""
        ...

    def marcar_eliminado(
        self, usuario_id: str, uso: UsoDePlantilla, ahora: datetime, expira_en: datetime
    ) -> None:
        """Deja una lápida, salvo que ya haya algo de una `versionTx` mayor."""
        ...

    def contar_vivos(self, usuario_id: str, id_plantilla: str) -> int:
        """Las marcas vivas de la plantilla (sin lápidas), con consistencia fuerte."""
        ...

    def obtener_conteo(self, usuario_id: str, id_plantilla: str) -> ConteoGuardado | None: ...

    def guardar_conteo(
        self,
        usuario_id: str,
        id_plantilla: str,
        conteo: ConteoGuardado,
        version_esperada: int | None,
        ahora: datetime,
    ) -> None:
        """Escribe con `version = :esperada` (o "no existe" si es None); si no, `ConteoCambiado`."""
        ...

    def conteos_del_usuario(self, usuario_id: str) -> dict[str, int]:
        """`{id_plantilla: usos}` de todos los contadores del usuario (para el listado)."""
        ...
