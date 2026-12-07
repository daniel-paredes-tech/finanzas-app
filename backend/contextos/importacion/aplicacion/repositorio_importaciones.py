"""Puerto: las importaciones (`IMPORT#`) y su cupo diario (`IMPORTCUPO#`), ADR 0020."""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol

from contextos.importacion.dominio.importacion import Estado, Importacion, Informe


class RepositorioDeImportaciones(Protocol):
    def crear_con_cupo(
        self, usuario_id: str, importacion: Importacion, dia: date, limite: int
    ) -> None:
        """Crea la importación y gasta una del cupo del día, **juntas** (atómico).

        Lanza `ImportacionYaExiste` (sin gastar cupo) o `LimiteDeImportaciones` (sin crearla).
        """
        ...

    def obtener(self, usuario_id: str, id_: str) -> Importacion | None: ...

    def empezar_proceso(self, usuario_id: str, id_: str, ahora: datetime) -> bool:
        """Pasa a `PROCESANDO` si está esperando el archivo **o ya procesándose** (un reintento
        tras un fallo a medias). False si no existe o ya terminó (un evento de S3 repetido)."""
        ...

    def terminar(
        self, usuario_id: str, id_: str, estado: Estado, informe: Informe, ahora: datetime
    ) -> None:
        """Guarda el estado final y el informe, solo si sigue `PROCESANDO`. Si no, no hace nada:
        otro intento ya la terminó con el mismo resultado."""
        ...
