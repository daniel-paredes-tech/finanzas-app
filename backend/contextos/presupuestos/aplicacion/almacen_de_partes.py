"""Puerto: las partes de presupuestos en el bucket de portabilidad (mejora 05, ADR 0036).

El adaptador de S3 solo toca `presupuestos.parte.json`, `presupuestos.import.json` y
`presupuestos.resultado.json`: la política IAM del rol no le deja más (FF-27).
"""

from typing import Protocol


class AlmacenDePartes(Protocol):
    def escribir_parte_exportada(self, usuario_id: str, id_: str, contenido: bytes) -> None: ...

    def leer_parte_importada(self, usuario_id: str, id_: str) -> bytes | None:
        """La parte de la importación `id_`, o None si ya no está (caducó)."""
        ...

    def escribir_resultado(self, usuario_id: str, id_: str, contenido: bytes) -> bool:
        """El resultado de la importación. El primero gana: si ya había uno, False."""
        ...
