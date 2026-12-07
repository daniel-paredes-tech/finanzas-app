"""La huella de un movimiento no importado (ADR 0020, E8): su fecha y su importe con signo.

Sirve para avisar de que una fila del extracto se parece a algo apuntado a mano (o a un
recurrente). Es una copia mínima, escrita desde los eventos de transacciones, con su `versionTx`
para descartar los atrasados (el patrón de los ADR 0017 y 0018).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from contextos.importacion.dominio.errores import HuellaInvalida

_ID = re.compile(r"[A-Za-z0-9-]{1,128}")


@dataclass(frozen=True, slots=True)
class Huella:
    id_transaccion: str
    fecha: date
    importe_con_signo: int  # negativo en un gasto, como en el extracto
    version_tx: int

    def __post_init__(self) -> None:
        if not isinstance(self.id_transaccion, str) or not _ID.fullmatch(self.id_transaccion):
            raise HuellaInvalida("id_transaccion no válido.")
        if not isinstance(self.fecha, date):
            raise HuellaInvalida("fecha no válida.")
        if type(self.importe_con_signo) is not int or self.importe_con_signo == 0:
            raise HuellaInvalida("importe no válido.")
        if type(self.version_tx) is not int or self.version_tx < 1:
            raise HuellaInvalida("version_tx debe ser un entero desde 1.")

    @property
    def misma_fecha_e_importe(self) -> tuple[date, int]:
        return self.fecha, self.importe_con_signo
