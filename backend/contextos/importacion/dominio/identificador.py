"""El ID determinista de cada fila (CLAUDE.md 3.5, ADR 0020 E7).

`IMP-` + SHA-256 de la lista `[fecha, importe, concepto, ocurrencia]` (`compartido.ids`):
- fecha en ISO, importe en céntimos **con signo** y el concepto ya limpio (espacios colapsados);
- `ocurrencia` numera las filas idénticas del mismo archivo, en su orden (dos cafés iguales el
  mismo día son dos movimientos). El número de línea no entra: reordenar o añadir otras filas
  no cambia los IDs.

Reimportar el mismo archivo da los mismos IDs, y por eso no duplica nada.
"""

from __future__ import annotations

from collections.abc import Sequence

from compartido.ids import id_por_hash
from contextos.importacion.dominio.extracto import FilaDelExtracto

PREFIJO = "IMP-"


def ids_de(filas: Sequence[FilaDelExtracto]) -> list[str]:
    vistas: dict[tuple[str, str, str], int] = {}
    ids: list[str] = []
    for fila in filas:
        partes = (fila.fecha.isoformat(), str(fila.importe_centimos), fila.concepto)
        ocurrencia = vistas.get(partes, 0) + 1
        vistas[partes] = ocurrencia
        ids.append(PREFIJO + id_por_hash(*partes, str(ocurrencia)))
    return ids
