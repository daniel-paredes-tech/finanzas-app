"""Puerto del notificador: cómo llega un aviso a la persona (hoy, email por SNS; ADR 0022).

Cambiar a otro canal (SES, push) es escribir otro adaptador, sin tocar el caso de uso.
"""

from typing import Protocol

from contextos.presupuestos.dominio.aviso import AvisoDePresupuesto


class Notificador(Protocol):
    def enviar(self, usuario_id: str, aviso: AvisoDePresupuesto) -> None:
        """Envía el aviso solo a esa persona. Si falla, lanza una excepción."""
        ...
