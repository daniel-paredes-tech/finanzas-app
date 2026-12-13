"""Puerto `RedactorDeResumen`: quien escribe el comentario del mes (hoy, Bedrock; ADR 0026).

Recibe **solo** el resumen, sin el usuario: por la forma del puerto no hay manera de que la IA
reciba quién es la persona (docs/producto.md, "Privacidad"). Cambiar de modelo o de proveedor es
escribir otro adaptador.
"""

from typing import Protocol

from contextos.resumen_ia.dominio.comentario import Comentario
from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes


class RedaccionImposible(Exception):
    """El modelo respondió, pero no con un comentario válido: el email sale sin comentario.

    Un fallo del servicio (límite de peticiones, permisos, caída) **no** es esto: se propaga y
    se reintenta.
    """


class RedactorDeResumen(Protocol):
    def redactar(self, resumen: ResumenDelMes) -> Comentario: ...
