"""Lo que intercambian el publicador de eventos y los traductores de cada contexto (ADR 0015).

Es técnico, sin negocio: un cambio de un ítem tal como llega del stream (ya deserializado) y el
evento en que lo traduce el contexto dueño. Vive aquí para que los contextos no importen nada de
`plataforma/`: la dependencia va solo de `plataforma/` hacia los traductores.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Protocol


class TipoDeCambio(StrEnum):
    """El `eventName` de un registro de DynamoDB Streams."""

    INSERT = "INSERT"
    MODIFY = "MODIFY"
    REMOVE = "REMOVE"


@dataclass(frozen=True, slots=True)
class EventoTraducido:
    """Lo que el contexto dueño sabe del evento. La envoltura (`idEvento`...) la pone el publicador.

    - `fuente`: el `source` de EventBridge (`finanzas.<contexto>`).
    - `nombre`: el `detail-type` (`TransaccionRegistrada`).
    - `version`: la versión del esquema del evento (`detail.version`).
    - `usuario_id`: el dueño del ítem, sacado de su clave.
    - `datos`: el resto del `detail`, ya en tipos de JSON (sin `Decimal`).
    - `correlation_id` y `ocurrido_en`: si el ítem los guarda; si no, los pone el publicador.
    """

    fuente: str
    nombre: str
    version: int
    usuario_id: str
    datos: Mapping[str, Any]
    correlation_id: str | None = None
    ocurrido_en: str | None = None


class Traductor(Protocol):
    """Convierte un cambio de un ítem en su evento de dominio, o en ninguno.

    `nueva` falta en un `REMOVE` y `vieja` en un `INSERT`. Si el ítem no se puede leer (corrupto
    o de una versión futura), lanza una excepción: el publicador no la oculta, porque reintentar
    o llevar el registro a la cola de fallidos es lo correcto.
    """

    def __call__(
        self,
        tipo: TipoDeCambio,
        nueva: Mapping[str, Any] | None,
        vieja: Mapping[str, Any] | None,
    ) -> EventoTraducido | None: ...
