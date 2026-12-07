"""Lo que informes recibe de los eventos de transacción, ya validado en el borde (entrada/).

Es la entrada de los casos de uso: no sabe nada de EventBridge ni de JSON.
"""

from __future__ import annotations

from dataclasses import dataclass

from contextos.informes.dominio.movimiento import Movimiento


@dataclass(frozen=True, slots=True)
class TransaccionRecibida:
    """Una transacción del evento: el movimiento y sus etiquetas (solo las usa el índice)."""

    movimiento: Movimiento
    etiquetas: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Registrada:
    transaccion: TransaccionRecibida


@dataclass(frozen=True, slots=True)
class Modificada:
    antes: TransaccionRecibida
    despues: TransaccionRecibida


@dataclass(frozen=True, slots=True)
class Eliminada:
    transaccion: TransaccionRecibida


CambioDeTransaccion = Registrada | Modificada | Eliminada
