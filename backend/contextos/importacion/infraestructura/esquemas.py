"""Versiones de esquema de los ítems de importacion y sus upcasters (CLAUDE.md 3.4, ADR 0006).

Una cadena por `tipoEntidad`. Toda lectura de un ítem pasa por `actualizar` antes de usarlo,
así que el resto del código solo conoce la versión actual. Cuando un formato cambie, se sube
`version_actual` y se añade su paso (`pasos[1]` convierte v1 en v2), sin tocar quien lo lee.

El cupo diario (`IMPORTCUPO#`) no tiene cadena: es un contador con TTL que nadie lee como
entidad (solo lo usa la condición de la escritura).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters

IMPORTACION = CadenaDeUpcasters("Importacion", version_actual=1, pasos={})
SOLICITUD = CadenaDeUpcasters("SolicitudTransaccion", version_actual=1, pasos={})
HUELLA = CadenaDeUpcasters("HuellaTransaccion", version_actual=1, pasos={})


class ItemDeImportacionCorrupto(Exception):
    """El ítem no se puede llevar a la versión actual (sin versión, futura o de otro tipo)."""


def actualizar(cadena: CadenaDeUpcasters, item: Mapping[str, Any]) -> dict[str, Any]:
    """El ítem en la versión actual. El mensaje no incluye el contenido: puede acabar en logs."""
    try:
        return cadena.actualizar(item)
    except ErrorDeUpcasters as error:
        raise ItemDeImportacionCorrupto(
            f"{cadena.tipo_entidad} no válido ({type(error).__name__})."
        ) from None
