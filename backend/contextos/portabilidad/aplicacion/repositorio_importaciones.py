"""Puerto: las importaciones de portabilidad (`IMPORTCOMPLETA#`) y su cupo diario, plan 4.

Cada cambio de estado es una escritura condicional al estado actual: devuelve False si no se
ha podido aplicar (otro proceso se adelantó o el estado ya es otro), nunca lanza por eso.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol

from contextos.portabilidad.dominio.importacion_completa import ImportacionCompleta
from contextos.portabilidad.dominio.resultados import Resultado
from contextos.portabilidad.dominio.resumen import Resumen


class RepositorioDeImportaciones(Protocol):
    def crear_con_cupo(
        self, usuario_id: str, importacion: ImportacionCompleta, dia: date, limite: int
    ) -> None:
        """`ImportacionYaExiste` (sin gastar cupo) o `CupoAgotado` (sin crearla)."""
        ...

    def obtener(self, usuario_id: str, id_: str) -> ImportacionCompleta | None: ...

    def empezar_validacion(self, usuario_id: str, id_: str, etag: str, ahora: datetime) -> bool:
        """ESPERANDO_ARCHIVO → VALIDANDO con el `etag` del archivo; o sigue VALIDANDO si es el
        mismo `etag` (la misma notificación otra vez). Otro archivo en validación no entra."""
        ...

    def dejar_borrador(
        self, usuario_id: str, id_: str, resumen: Resumen, ahora: datetime
    ) -> bool: ...

    def rechazar(self, usuario_id: str, id_: str, motivo: str) -> bool: ...

    def confirmar(self, usuario_id: str, id_: str, ahora: datetime) -> bool:
        """BORRADOR → CONFIRMADA, solo antes de `confirmable_hasta`."""
        ...

    def guardar_resultado(
        self, usuario_id: str, id_: str, contexto: str, resultado: Resultado
    ) -> bool:
        """El resultado de una parte. El primero gana: si ya había uno, False y no cambia."""
        ...

    def completar(self, usuario_id: str, id_: str) -> bool:
        """CONFIRMADA → COMPLETADA."""
        ...
