"""Puerto del notificador: cómo llega el resumen a la persona (hoy, email por SNS; ADR 0026).

Cambiar de canal (SES, push) es escribir otro adaptador, sin tocar el caso de uso.
"""

from typing import Protocol

from contextos.resumen_ia.dominio.comentario import Comentario
from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes


class Notificador(Protocol):
    def enviar(
        self, usuario_id: str, resumen: ResumenDelMes, comentario: Comentario | None
    ) -> None:
        """Envía el resumen solo a esa persona. Si falla, lanza una excepción."""
        ...
