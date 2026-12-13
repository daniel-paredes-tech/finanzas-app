"""Puerto: las colas SQS del proyecto con mensajes pendientes (ADR 0016 y 0027).

Pueden guardar datos de la persona y no se pueden buscar por usuario:
- las de fallidos (`…-fallidos`), hasta 4 días;
- las de trabajo (`finanzas-solicitudes-transacciones`, `finanzas-tickets-subidos`): un mensaje
  pendiente de esa persona escribiría sus datos **después** del borrado (revisión de
  arquitectura de la etapa 9, B1).
El borrado avisa de todas las que tengan mensajes (docs/producto.md, "Privacidad").
"""

from typing import Protocol


class ColasConMensajes(Protocol):
    def con_mensajes(self) -> dict[str, int]:
        """Nombre de cada cola del proyecto con mensajes (visibles o en vuelo, aproximados)."""
        ...
