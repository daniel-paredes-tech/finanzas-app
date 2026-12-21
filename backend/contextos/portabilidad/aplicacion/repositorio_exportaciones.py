"""Puerto: las exportaciones (`EXPORT#`) y su cupo diario (`PORTCUPO#`), plan 4."""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol

from contextos.portabilidad.dominio.exportacion import Exportacion
from contextos.portabilidad.dominio.recuento import Recuento


class RepositorioDeExportaciones(Protocol):
    def crear_con_cupo(
        self, usuario_id: str, exportacion: Exportacion, dia: date, limite: int
    ) -> None:
        """Crea la exportación y gasta una del cupo del `dia`, las dos o ninguna.

        `ExportacionYaExiste` si el id ya existe (sin gastar cupo); `CupoAgotado` si ya hay
        `limite` exportaciones ese día (sin crearla).
        """
        ...

    def obtener(self, usuario_id: str, id_: str) -> Exportacion | None: ...

    def marcar_lista(
        self, usuario_id: str, id_: str, ahora: datetime, recuento: Recuento, tamano_bytes: int
    ) -> bool:
        """PREPARANDO → LISTA, condicional. False si ya no estaba PREPARANDO (otra montadora)."""
        ...

    def marcar_fallida(self, usuario_id: str, id_: str, motivo: str) -> bool:
        """PREPARANDO → FALLIDA, condicional. False si ya no estaba PREPARANDO."""
        ...
