"""Caso de uso: reflejar un evento de transacción en el índice de etiquetas (ADR 0017).

Mismo patrón que las copias: escritura condicional por `versionTx` y lápidas. Así es
naturalmente idempotente y tolerante al desorden, sin ítems `EVENTO#`.
- Registrada: entrada para cada etiqueta.
- Modificada: entrada para las de `despues` y lápida (con la versión de `despues`) para las
  que estaban en `antes` y ya no están.
- Eliminada: lápida para todas.
"""

from __future__ import annotations

from contextos.informes.aplicacion.cambio_de_transaccion import (
    CambioDeTransaccion,
    Eliminada,
    Modificada,
    Registrada,
)
from contextos.informes.aplicacion.lapidas import VIDA_DE_UNA_LAPIDA
from contextos.informes.aplicacion.reloj import Reloj
from contextos.informes.aplicacion.repositorio_indice_etiquetas import (
    RepositorioDeIndiceDeEtiquetas,
)


class ActualizarIndiceDeEtiquetas:
    def __init__(self, indice: RepositorioDeIndiceDeEtiquetas, reloj: Reloj) -> None:
        self._indice = indice
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, cambio: CambioDeTransaccion) -> None:
        ahora = self._reloj()
        expira_en = ahora + VIDA_DE_UNA_LAPIDA
        match cambio:
            case Registrada(transaccion):
                for etiqueta in transaccion.etiquetas:
                    self._indice.indexar(usuario_id, etiqueta, transaccion.movimiento, ahora)
            case Modificada(antes, despues):
                for etiqueta in despues.etiquetas:
                    self._indice.indexar(usuario_id, etiqueta, despues.movimiento, ahora)
                for etiqueta in sorted(set(antes.etiquetas) - set(despues.etiquetas)):
                    self._indice.desindexar(
                        usuario_id,
                        etiqueta,
                        antes.movimiento,
                        despues.movimiento.version,
                        ahora,
                        expira_en,
                    )
            case Eliminada(transaccion):
                movimiento = transaccion.movimiento
                for etiqueta in transaccion.etiquetas:
                    self._indice.desindexar(
                        usuario_id, etiqueta, movimiento, movimiento.version, ahora, expira_en
                    )
