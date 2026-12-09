"""Puerto del repositorio de presupuestos (`Protocol`).

El adaptador de DynamoDB vive en `infraestructura/`; los tests usan uno en memoria. Todas las
operaciones reciben el `usuario_id`: un presupuesto de otra persona no existe.
"""

from typing import Protocol

from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.presupuesto import Presupuesto


class RepositorioDePresupuestos(Protocol):
    def crear(self, usuario_id: str, presupuesto: Presupuesto) -> None:
        """Guarda un presupuesto nuevo. `PresupuestoYaExiste` si ya hay uno de esa categoría
        (la API lo responde con 412, ADR 0022). Si lo guardado es exactamente este (un reintento
        de una escritura que ya se aplicó), no es un error."""
        ...

    def obtener(self, usuario_id: str, categoria: CategoriaGasto) -> Presupuesto | None: ...

    def guardar_edicion(
        self, usuario_id: str, presupuesto: Presupuesto, version_esperada: int
    ) -> None:
        """Sustituye el presupuesto si sigue en `version_esperada`.

        `PresupuestoNoEncontrado` o `VersionDistinta`. Si lo guardado ya es exactamente
        `presupuesto` (reintento de una edición aplicada), no es un error.
        """
        ...

    def eliminar(self, usuario_id: str, categoria: CategoriaGasto, version_esperada: int) -> None:
        """`PresupuestoNoEncontrado` o `VersionDistinta`."""
        ...

    def listar(self, usuario_id: str) -> list[Presupuesto]:
        """Todos los del usuario (como mucho uno por categoría), ordenados por categoría."""
        ...
