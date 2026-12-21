"""El almacén de partes de cada contexto dueño (plantillas, presupuestos, recurrentes y
transacciones), en memoria.

Cada contexto define su propio puerto (los contextos no se importan entre sí) con estos métodos:
- `escribir_parte_exportada(usuario_id, id_exportacion, contenido: bytes)`: la parte de una
  exportación (`<contexto>.parte.json`).
- `leer_parte_importada(usuario_id, id_importacion) -> bytes | None`: su parte de una
  importación (`<contexto>.import.json`), o None si ya no está (caducó).
- `escribir_resultado(usuario_id, id_importacion, contenido: bytes) -> bool`: el resultado
  (`<contexto>.resultado.json`). **El primero gana**: si ya había uno devuelve False y no lo cambia.
"""

import json
from typing import Any


class AlmacenDeParteEnMemoria:
    def __init__(self) -> None:
        self.exportadas: dict[tuple[str, str], bytes] = {}
        self.importadas: dict[tuple[str, str], bytes] = {}
        self.resultados: dict[tuple[str, str], bytes] = {}

    def escribir_parte_exportada(self, usuario_id: str, id_: str, contenido: bytes) -> None:
        self.exportadas[(usuario_id, id_)] = contenido

    def leer_parte_importada(self, usuario_id: str, id_: str) -> bytes | None:
        return self.importadas.get((usuario_id, id_))

    def escribir_resultado(self, usuario_id: str, id_: str, contenido: bytes) -> bool:
        if (usuario_id, id_) in self.resultados:
            return False
        self.resultados[(usuario_id, id_)] = contenido
        return True

    # --- Ayudas de los tests ---
    def parte_exportada(self, usuario_id: str, id_: str) -> dict[str, Any]:
        cargado: dict[str, Any] = json.loads(self.exportadas[(usuario_id, id_)])
        return cargado

    def poner_parte(self, usuario_id: str, id_: str, contexto: str, elementos: list[Any]) -> None:
        cuerpo = json.dumps({"formatVersion": 1, contexto: elementos}).encode("utf-8")
        self.importadas[(usuario_id, id_)] = cuerpo

    def resultado(self, usuario_id: str, id_: str) -> dict[str, Any]:
        cargado: dict[str, Any] = json.loads(self.resultados[(usuario_id, id_)])
        return cargado
