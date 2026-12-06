"""Puerto: el índice `TAG#` de movimientos por etiqueta (ADR 0017, decisión 4)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from contextos.informes.dominio.movimiento import Movimiento, TipoMovimiento


@dataclass(frozen=True, slots=True)
class EntradaDeEtiqueta:
    """Un movimiento con una etiqueta: lo que leerá la API de etiquetas (etapa 6)."""

    etiqueta: str
    fecha: date
    id: str
    version: int
    tipo: TipoMovimiento
    importe_centimos: int


class RepositorioDeIndiceDeEtiquetas(Protocol):
    def indexar(
        self, usuario_id: str, etiqueta: str, movimiento: Movimiento, ahora: datetime
    ) -> None:
        """Escribe la entrada solo si no hay otra (ni una lápida) de versión igual o mayor."""
        ...

    def desindexar(
        self,
        usuario_id: str,
        etiqueta: str,
        movimiento: Movimiento,
        version: int,
        ahora: datetime,
        expira_en: datetime,
    ) -> None:
        """Deja una lápida con `version` en la entrada de `movimiento` (su fecha y su id), salvo
        que ya haya algo de una versión mayor."""
        ...

    def con_etiqueta(self, usuario_id: str, etiqueta: str) -> list[EntradaDeEtiqueta]:
        """Las entradas vivas de una etiqueta, por fecha."""
        ...
