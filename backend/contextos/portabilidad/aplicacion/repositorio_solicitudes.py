"""Puerto: el outbox de las transacciones que pide una importación (`PORTSOLTX#`, plan 4).

Del INSERT de cada solicitud sale `TransaccionSolicitada` (publicador). Transacciones la crea con
`attribute_not_exists` y su guarda `TXID#`, así que pedir dos veces no duplica nada.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Protocol


class ResultadoDeRegistro(Enum):
    NUEVA = "nueva"
    # Un reintento de esta misma importación: ya se pidió, pero cuenta como pedida en ella.
    YA_DE_ESTA_IMPORTACION = "ya-de-esta-importacion"
    # Otra importación de los últimos 30 días ya la pidió.
    YA_PEDIDA_ANTES = "ya-pedida-antes"


class RepositorioDeSolicitudes(Protocol):
    def registrar(
        self, usuario_id: str, solicitud: dict[str, Any], id_importacion: str, ahora: datetime
    ) -> ResultadoDeRegistro:
        """Escribe la solicitud (la transacción tal como viene en el archivo) si no existe."""
        ...
