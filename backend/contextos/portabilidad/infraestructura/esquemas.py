"""Versiones de esquema de los ítems de portabilidad y sus upcasters (CLAUDE.md 3.4, ADR 0006).

Una cadena por `tipoEntidad`. Toda lectura de un ítem pasa por `actualizar` antes de usarlo.
El cupo diario (`PORTCUPO#`) no tiene cadena ni `tipoEntidad`: es un contador con TTL que nadie
lee como entidad (solo lo usa la condición de la escritura, ADR 0035, punto 7).
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters

_PARTES = ("transacciones", "plantillas", "presupuestos", "recurrentes")


def _importacion_v1_a_v2(item: dict[str, Any]) -> dict[str, Any]:
    """v1 no tenía `resumen.descartes` (D10): una importación de antes no descartó nada."""
    resumen = item.get("resumen")
    if isinstance(resumen, dict) and "descartes" not in resumen:
        resumen["descartes"] = {c: {"noValidos": 0, "motivos": []} for c in _PARTES}
    return item


EXPORTACION = CadenaDeUpcasters("Exportacion", version_actual=1, pasos={})
IMPORTACION_COMPLETA = CadenaDeUpcasters(
    "ImportacionCompleta", version_actual=2, pasos={1: _importacion_v1_a_v2}
)
SOLICITUD = CadenaDeUpcasters("SolicitudTransaccionPortabilidad", version_actual=1, pasos={})


class ItemDePortabilidadCorrupto(Exception):
    """El ítem no se puede llevar a la versión actual (sin versión, futura o de otro tipo)."""


def actualizar(cadena: CadenaDeUpcasters, item: Mapping[str, Any]) -> dict[str, Any]:
    """El ítem en la versión actual. El mensaje no incluye el contenido: puede acabar en logs."""
    try:
        return cadena.actualizar(item)
    except ErrorDeUpcasters as error:
        raise ItemDePortabilidadCorrupto(
            f"{cadena.tipo_entidad} no válido ({type(error).__name__})."
        ) from None
