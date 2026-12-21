"""Puerto: leer todas las transacciones de una persona por páginas (mejora 05, exportar)."""

from typing import Any, Protocol

from contextos.transacciones.dominio.transaccion import Transaccion


class LectorDeTransacciones(Protocol):
    def pagina(
        self, usuario_id: str, *, limite: int, despues_de: Any
    ) -> tuple[list[Transaccion], Any]:
        """Como mucho `limite` transacciones a partir del cursor `despues_de` (None: desde el
        principio). Devuelve la página y el cursor de la siguiente, o None si era la última."""
        ...
