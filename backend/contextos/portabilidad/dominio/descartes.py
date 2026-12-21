"""Los elementos de una parte que la validadora deja fuera: cuántos y por qué (D10)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Descartes:
    no_validos: int = 0
    motivos: tuple[str, ...] = ()

    def con(self, motivo: str) -> Descartes:
        """Uno más; el motivo se añade una sola vez, en el orden en que aparece."""
        motivos = self.motivos if motivo in self.motivos else (*self.motivos, motivo)
        return Descartes(self.no_validos + 1, motivos)
