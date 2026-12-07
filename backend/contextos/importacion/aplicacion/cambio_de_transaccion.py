"""Lo que el proyector de huellas sabe de un evento de transacción (ADR 0020, E8)."""

from __future__ import annotations

from dataclasses import dataclass

from contextos.importacion.dominio.huella import Huella


@dataclass(frozen=True, slots=True)
class HuellaRegistrada:
    huella: Huella


@dataclass(frozen=True, slots=True)
class HuellaEliminada:
    huella: Huella


@dataclass(frozen=True, slots=True)
class HuellaModificada:
    """Una edición sin cambio de fecha (ADR 0002): el importe pudo cambiar."""

    antes: Huella
    despues: Huella


CambioDeHuella = HuellaRegistrada | HuellaEliminada | HuellaModificada
