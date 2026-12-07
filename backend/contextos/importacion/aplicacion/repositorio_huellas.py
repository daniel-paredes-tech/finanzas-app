"""Puerto: las huellas de los movimientos no importados (`IMPHUELLA#`, ADR 0020 E8).

Escrituras condicionales por `versionTx`, como las copias de informes (ADR 0017): un evento
repetido o atrasado no cambia nada y no es un error.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol

from contextos.importacion.dominio.huella import Huella


class RepositorioDeHuellas(Protocol):
    def registrar(self, usuario_id: str, huella: Huella, ahora: datetime) -> None:
        """Huella viva, salvo que haya otra (viva o lápida) de una `versionTx` igual o mayor."""
        ...

    def marcar_eliminada(
        self, usuario_id: str, huella: Huella, ahora: datetime, expira_en: datetime
    ) -> None:
        """Lápida, salvo que haya algo de una `versionTx` mayor."""
        ...

    def parecidas(self, usuario_id: str, fecha: date, importe_con_signo: int) -> list[str]:
        """Los ids de los movimientos vivos con esa fecha e importe."""
        ...
