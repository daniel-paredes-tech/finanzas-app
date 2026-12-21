"""Puerto: donde transacciones deja su parte de una exportación (mejora 05, ADR 0036).

El adaptador de S3 escribe `<sub>/exportaciones/<id>/transacciones.parte.json`; la política IAM
del rol solo le deja tocar ese objeto (FF-27).
"""

from typing import Protocol


class AlmacenDePartes(Protocol):
    def escribir_parte_exportada(self, usuario_id: str, id_: str, contenido: bytes) -> None:
        """Escribe (o sustituye) la parte de transacciones de la exportación `id_`."""
        ...
