"""Puerto: las copias `INFTX#` de los movimientos (modelo de lectura, ADR 0017)."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from compartido.mes import Mes
from contextos.informes.dominio.movimiento import Movimiento


class RepositorioDeCopias(Protocol):
    def guardar(self, usuario_id: str, movimiento: Movimiento, ahora: datetime) -> None:
        """Escribe la copia **solo si** no hay otra con una `versionTx` igual o mayor (ni una
        lápida de esa versión o mayor). Si la hay, no hace nada: el evento es repetido o
        atrasado. No es un error."""
        ...

    def marcar_eliminado(
        self, usuario_id: str, movimiento: Movimiento, ahora: datetime, expira_en: datetime
    ) -> None:
        """Deja una lápida en lugar de la copia, salvo que ya haya algo de una versión mayor."""
        ...

    def movimientos_del_mes(self, usuario_id: str, mes: Mes) -> list[Movimiento]:
        """Las copias vivas del mes (sin lápidas), leídas con consistencia fuerte."""
        ...
