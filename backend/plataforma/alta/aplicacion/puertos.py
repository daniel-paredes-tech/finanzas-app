"""Puertos del alta (ADR 0030)."""

from __future__ import annotations

from typing import Protocol


class HashDelCodigo(Protocol):
    def leer(self) -> str | None:
        """El hash del código vigente, o `None` si no hay ninguno configurado."""
        ...


class ContadorDePersonas(Protocol):
    def contar(self) -> int:
        """Cuántas cuentas hay, también las que aún no han confirmado su email."""
        ...


class SuscripcionesDeAvisos(Protocol):
    def suscribir(self, email: str, usuario_id: str) -> None:
        """Suscribe el email a los avisos de esa persona (filtro por su `sub`). Repetirlo no
        crea otra suscripción."""
        ...
