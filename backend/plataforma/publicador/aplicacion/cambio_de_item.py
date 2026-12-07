"""Un cambio de un ítem tal como llega del stream, ya deserializado y sin nada de AWS."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from compartido.eventos import TipoDeCambio


@dataclass(frozen=True, slots=True)
class CambioDeItem:
    """- `id_registro`: el `eventID` del registro. No cambia entre reintentos: es el `idEvento`.
    - `posicion`: el `SequenceNumber`, lo que se devuelve a Lambda para reintentar desde aquí.
    - `nueva` / `vieja`: las imágenes del ítem (falta `nueva` en un REMOVE y `vieja` en un INSERT).
    - `aproximado_en`: cuándo se escribió el registro (ISO 8601 en UTC con `Z`).
    """

    id_registro: str
    posicion: str
    tipo: TipoDeCambio
    nueva: Mapping[str, Any] | None
    vieja: Mapping[str, Any] | None
    aproximado_en: str

    @property
    def tipo_entidad(self) -> object:
        imagen = self.nueva if self.nueva is not None else self.vieja
        return None if imagen is None else imagen.get("tipoEntidad")
