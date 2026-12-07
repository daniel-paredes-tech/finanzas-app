"""El uso de una plantilla: una transacción registrada desde ella, en una versión (ADR 0018).

Los dos ids forman parte de la SK de la marca (`USOPLANTILLA#<plantilla>#<tx>`), así que son
ids opacos sin `#` (el `IdOrigen` y el `IdTransaccion` de los contratos de eventos).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from contextos.plantillas.dominio.errores import UsoInvalido

_ID = re.compile(r"[A-Za-z0-9-]{1,128}")


@dataclass(frozen=True, slots=True)
class UsoDePlantilla:
    id_plantilla: str
    id_transaccion: str
    version_tx: int

    def __post_init__(self) -> None:
        for nombre, valor in (
            ("id_plantilla", self.id_plantilla),
            ("id_transaccion", self.id_transaccion),
        ):
            if not isinstance(valor, str) or not _ID.fullmatch(valor):
                raise UsoInvalido(f"{nombre} no es un id válido.")
        if type(self.version_tx) is not int or self.version_tx < 1:
            raise UsoInvalido("version_tx debe ser un entero desde 1.")
