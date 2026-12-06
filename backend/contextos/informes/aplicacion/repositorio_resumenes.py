"""Puerto: los resúmenes `SUMMARY#` guardados, con su versión de bloqueo optimista."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from compartido.mes import Mes
from contextos.informes.dominio.resumen_mensual import ResumenMensual


class ResumenCambiado(Exception):
    """Otro recálculo escribió el resumen entre la lectura y la escritura."""


@dataclass(frozen=True, slots=True)
class ResumenGuardado:
    resumen: ResumenMensual
    version: int
    creado_en: datetime
    recalculado_en: datetime


class RepositorioDeResumenes(Protocol):
    def obtener(self, usuario_id: str, mes: Mes) -> ResumenGuardado | None: ...

    def guardar(
        self, usuario_id: str, guardado: ResumenGuardado, version_esperada: int | None
    ) -> None:
        """Escribe con `version = :esperada` (o "no existe" si `version_esperada` es None).
        Si no coincide, lanza `ResumenCambiado`."""
        ...

    def listar(self, usuario_id: str, desde: Mes, hasta: Mes) -> list[ResumenGuardado]:
        """Los resúmenes guardados entre los dos meses, ambos incluidos, en orden."""
        ...
