"""Inventario: lo que hay de una persona (lo que `--simular` muestra), sin valores."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from plataforma.borrado.aplicacion.suscripciones import SuscripcionesEncontradas


@dataclass(frozen=True, slots=True)
class Inventario:
    usuario: str
    cuenta: bool
    items_por_tipo: dict[str, int]  # por el prefijo de la SK: TX, SUMMARY, RECEIPT...
    archivos: dict[str, int]  # por bucket
    suscripciones: SuscripcionesEncontradas
    colas_con_mensajes: dict[str, int]

    @property
    def total_items(self) -> int:
        return sum(self.items_por_tipo.values())

    @property
    def vacio(self) -> bool:
        """Nada que borrar (los avisos de colas y suscripciones ajenas no cuentan)."""
        return (
            not self.cuenta
            and self.total_items == 0
            and not any(self.archivos.values())
            and not self.suscripciones.propias
        )


def por_tipo(claves: Iterable[str]) -> dict[str, int]:
    """El tipo de cada ítem por el prefijo de su SK (TX#2026-11-03#a → TX), ordenado."""
    return dict(sorted(Counter(clave.split("#", 1)[0] for clave in claves).items()))
