"""Caso de uso: suscribir a la persona recién confirmada a sus avisos (*Post confirmation*).

Los avisos (presupuestos y resumen mensual) llegan por el tema `finanzas-avisos` con un filtro
por `usuarioId` (ADR 0022). AWS envía a la persona un email para confirmar la suscripción.
"""

from __future__ import annotations

from plataforma.alta.aplicacion.puertos import SuscripcionesDeAvisos


class SuscribirALosAvisos:
    def __init__(self, suscripciones: SuscripcionesDeAvisos) -> None:
        self._suscripciones = suscripciones

    def ejecutar(self, usuario_id: str, email: str) -> None:
        self._suscripciones.suscribir(email, usuario_id)
