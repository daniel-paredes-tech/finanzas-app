"""Puerto: las solicitudes de transacción (`SOLICITUDTX#`), el outbox de importacion (ADR 0020).

Su `INSERT` en la tabla lo convierte el publicador en `TransaccionSolicitada`. Son permanentes:
son lo que hace que reimportar el mismo archivo no pida nada otra vez.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Protocol

from contextos.importacion.dominio.solicitud import SolicitudDeTransaccion


class ResultadoDeRegistro(Enum):
    NUEVA = "nueva"
    # La misma importación ya la había pedido: un reintento del procesador. Cuenta como nueva.
    YA_DE_ESTA_IMPORTACION = "ya-de-esta-importacion"
    YA_IMPORTADA_ANTES = "ya-importada-antes"  # de otra importación: no se vuelve a pedir


class RepositorioDeSolicitudes(Protocol):
    def registrar(
        self, usuario_id: str, solicitud: SolicitudDeTransaccion, ahora: datetime
    ) -> ResultadoDeRegistro:
        """La escribe solo si no existe (`attribute_not_exists`). Si existe, no la toca."""
        ...
