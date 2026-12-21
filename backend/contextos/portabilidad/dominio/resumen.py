"""Lo que la persona ve de un archivo antes de confirmar la importación (plan 7.2)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime

from contextos.portabilidad.dominio.descartes import Descartes
from contextos.portabilidad.dominio.recuento import Recuento


@dataclass(frozen=True, slots=True)
class Resumen:
    format_version: int
    exportado_en: datetime
    recuento: Recuento
    primera_fecha: date | None
    ultima_fecha: date | None
    # Lo que la validadora deja fuera, por contexto (D10). Vacío = nada descartado.
    descartes: Mapping[str, Descartes] = field(default_factory=dict)

    def descartes_de(self, contexto: str) -> Descartes:
        return self.descartes.get(contexto, Descartes())
