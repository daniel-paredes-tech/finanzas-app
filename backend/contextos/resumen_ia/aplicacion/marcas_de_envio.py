"""Puerto de las marcas de envío: "ya se envió el resumen de este mes" (ADR 0026, D3).

La marca se escribe **antes** de enviar, con una escritura condicional (CLAUDE.md 3.5): de dos
ejecuciones del mismo mes, solo una consigue marcar y solo esa envía.
"""

from typing import Protocol

from compartido.mes import Mes


class MarcasDeEnvio(Protocol):
    def ya_enviado(self, usuario_id: str, mes: Mes) -> bool:
        """Lectura previa para no pagar a la IA por un email que no se va a enviar."""
        ...

    def marcar(self, usuario_id: str, mes: Mes) -> bool:
        """True si la marca es nueva (hay que enviar); False si ya estaba."""
        ...

    def desmarcar(self, usuario_id: str, mes: Mes) -> None:
        """Quita la marca (si el envío ha fallado), para que un reintento vuelva a enviar."""
        ...
