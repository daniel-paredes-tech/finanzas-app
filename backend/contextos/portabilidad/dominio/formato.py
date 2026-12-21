"""La versión del formato del archivo y su upcaster (plan 4 y 8; CLAUDE.md 3.4).

`formatVersion` es independiente del `schemaVersion` de los ítems: el archivo es un contrato
público. La importación acepta la versión actual y la anterior; hoy solo existe la 1, así que
convertir es copiar.
"""

from __future__ import annotations

import copy
from typing import Any

FORMAT_VERSION_ACTUAL = 1
VERSIONES_ACEPTADAS = frozenset({FORMAT_VERSION_ACTUAL})


def convertir_a_actual(datos: dict[str, Any]) -> dict[str, Any]:
    """Una copia del archivo en la versión actual. Nunca modifica la entrada."""
    return copy.deepcopy(datos)
