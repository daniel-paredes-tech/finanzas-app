"""Dobles en memoria de los puertos de presupuestos, para los tests de los casos de uso.

El repositorio imita las escrituras condicionales y el bloqueo optimista. El adaptador de
DynamoDB pasa los mismos tests de comportamiento en tests/integracion/, así que este doble no
puede desviarse sin que se note.
"""

from datetime import UTC, datetime, timedelta

from compartido.mes import Mes
from contextos.presupuestos.dominio.aviso import AvisoDePresupuesto
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.errores import (
    PresupuestoNoEncontrado,
    PresupuestoYaExiste,
    VersionDistinta,
)
from contextos.presupuestos.dominio.presupuesto import Presupuesto

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
INICIO = datetime(2026, 12, 8, 10, 0, tzinfo=UTC)
DICIEMBRE = Mes(2026, 12)

Clave = tuple[str, CategoriaGasto]


class RelojFalso:
    """Avanza un minuto en cada llamada: así se ve qué instante usó cada operación."""

    def __init__(self, inicio: datetime = INICIO) -> None:
        self.actual = inicio - timedelta(minutes=1)

    def __call__(self) -> datetime:
        self.actual += timedelta(minutes=1)
        return self.actual


class RepositorioEnMemoria:
    def __init__(self) -> None:
        self.items: dict[Clave, Presupuesto] = {}

    def crear(self, usuario_id: str, presupuesto: Presupuesto) -> None:
        clave = (usuario_id, presupuesto.categoria)
        if clave in self.items:
            if self.items[clave] == presupuesto:
                return  # reintento de una escritura ya aplicada, como el adaptador real
            raise PresupuestoYaExiste()
        self.items[clave] = presupuesto

    def obtener(self, usuario_id: str, categoria: CategoriaGasto) -> Presupuesto | None:
        return self.items.get((usuario_id, categoria))

    def guardar_edicion(
        self, usuario_id: str, presupuesto: Presupuesto, version_esperada: int
    ) -> None:
        clave = (usuario_id, presupuesto.categoria)
        if self.items.get(clave) == presupuesto:
            return  # reintento de una edición ya aplicada, como el adaptador real
        self._comprobar_version(clave, version_esperada)
        self.items[clave] = presupuesto

    def eliminar(self, usuario_id: str, categoria: CategoriaGasto, version_esperada: int) -> None:
        clave = (usuario_id, categoria)
        self._comprobar_version(clave, version_esperada)
        del self.items[clave]

    def listar(self, usuario_id: str) -> list[Presupuesto]:
        return [p for (u, _), p in sorted(self.items.items()) if u == usuario_id]

    def _comprobar_version(self, clave: Clave, version_esperada: int) -> None:
        actual = self.items.get(clave)
        if actual is None:
            raise PresupuestoNoEncontrado()
        if actual.version != version_esperada:
            raise VersionDistinta()


class MarcasEnMemoria:
    def __init__(self) -> None:
        self.marcas: set[tuple[str, CategoriaGasto, Mes]] = set()

    def marcar(self, usuario_id: str, categoria: CategoriaGasto, mes: Mes) -> bool:
        clave = (usuario_id, categoria, mes)
        if clave in self.marcas:
            return False
        self.marcas.add(clave)
        return True

    def desmarcar(self, usuario_id: str, categoria: CategoriaGasto, mes: Mes) -> None:
        self.marcas.discard((usuario_id, categoria, mes))


class NotificadorFalso:
    def __init__(self, fallar_en: CategoriaGasto | None = None) -> None:
        self.enviados: list[tuple[str, AvisoDePresupuesto]] = []
        self.fallar_en = fallar_en

    def enviar(self, usuario_id: str, aviso: AvisoDePresupuesto) -> None:
        if aviso.categoria is self.fallar_en:
            raise ConnectionError("SNS no responde")
        self.enviados.append((usuario_id, aviso))
