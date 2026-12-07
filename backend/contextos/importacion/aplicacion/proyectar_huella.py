"""Caso de uso: mantener las huellas de los movimientos no importados (ADR 0020, E8).

Naturalmente idempotente y tolerante al desorden (escrituras condicionales por `versionTx`).
Si una edición cambia el importe, la huella vieja se cambia por una lápida **con la versión
nueva**: así un alta atrasada de la versión vieja no la resucita.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

from contextos.importacion.aplicacion.cambio_de_transaccion import (
    CambioDeHuella,
    HuellaEliminada,
    HuellaModificada,
    HuellaRegistrada,
)
from contextos.importacion.aplicacion.reloj import Reloj
from contextos.importacion.aplicacion.repositorio_huellas import RepositorioDeHuellas

# Más que cualquier reintento automático de AWS (como las lápidas de los ADR 0017 y 0018).
VIDA_DE_UNA_LAPIDA = timedelta(days=30)


class ProyectarHuella:
    def __init__(self, huellas: RepositorioDeHuellas, reloj: Reloj) -> None:
        self._huellas = huellas
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, cambio: CambioDeHuella) -> None:
        ahora = self._reloj()
        caduca = ahora + VIDA_DE_UNA_LAPIDA
        match cambio:
            case HuellaRegistrada(huella):
                self._huellas.registrar(usuario_id, huella, ahora)
            case HuellaEliminada(huella):
                self._huellas.marcar_eliminada(usuario_id, huella, ahora, caduca)
            case HuellaModificada(antes, despues):
                if antes.misma_fecha_e_importe != despues.misma_fecha_e_importe:
                    vieja = replace(antes, version_tx=despues.version_tx)
                    self._huellas.marcar_eliminada(usuario_id, vieja, ahora, caduca)
                self._huellas.registrar(usuario_id, despues, ahora)
