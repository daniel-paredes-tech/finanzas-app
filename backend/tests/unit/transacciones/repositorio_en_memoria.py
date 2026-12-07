"""Repositorio falso en memoria para los tests de los casos de uso.

Imita las reglas del puerto (escrituras condicionales, bloqueo optimista, mover al cambiar
la fecha) sin AWS. El adaptador de DynamoDB pasa los mismos tests de comportamiento del
puerto en tests/integracion/, así que este falso no puede desviarse sin que se note.
"""

from datetime import date

from compartido.mes import Mes
from contextos.transacciones.aplicacion.repositorio import ResultadoDeSolicitud
from contextos.transacciones.dominio.errores import (
    TransaccionNoEncontrada,
    TransaccionYaExiste,
    VersionDistinta,
)
from contextos.transacciones.dominio.transaccion import Transaccion

Clave = tuple[str, date, str]  # (usuario_id, fecha, id)


class RepositorioEnMemoria:
    def __init__(self) -> None:
        self.items: dict[Clave, Transaccion] = {}
        self.escrituras = 0
        # (usuario_id, id) de las transacciones borradas con marca (ADR 0020, D4).
        self.marcas_de_borrado: set[tuple[str, str]] = set()

    def crear(self, usuario_id: str, transaccion: Transaccion) -> None:
        clave = (usuario_id, transaccion.fecha, transaccion.id)
        if clave in self.items:
            if self.items[clave] == transaccion:
                return  # reintento de una escritura ya aplicada, como el adaptador real
            raise TransaccionYaExiste()
        self.items[clave] = transaccion
        self.escrituras += 1

    def obtener(self, usuario_id: str, fecha: date, id_: str) -> Transaccion | None:
        return self.items.get((usuario_id, fecha, id_))

    def guardar_edicion(
        self,
        usuario_id: str,
        fecha_anterior: date,
        transaccion: Transaccion,
        version_esperada: int,
    ) -> None:
        anterior = (usuario_id, fecha_anterior, transaccion.id)
        if transaccion.fecha == fecha_anterior and self.items.get(anterior) == transaccion:
            return  # reintento de una edición ya aplicada, como el adaptador real
        self._comprobar_version(anterior, version_esperada)
        nueva = (usuario_id, transaccion.fecha, transaccion.id)
        if nueva != anterior and nueva in self.items:
            raise TransaccionYaExiste()
        del self.items[anterior]
        self.items[nueva] = transaccion
        self.escrituras += 1

    def eliminar(
        self,
        usuario_id: str,
        fecha: date,
        id_: str,
        version_esperada: int,
        *,
        dejar_marca: bool = False,
    ) -> None:
        clave = (usuario_id, fecha, id_)
        self._comprobar_version(clave, version_esperada)
        del self.items[clave]
        if dejar_marca:
            self.marcas_de_borrado.add((usuario_id, id_))
        self.escrituras += 1

    def crear_solicitada(self, usuario_id: str, transaccion: Transaccion) -> ResultadoDeSolicitud:
        if (usuario_id, transaccion.id) in self.marcas_de_borrado:
            return ResultadoDeSolicitud.BORRADA_A_PROPOSITO
        clave = (usuario_id, transaccion.fecha, transaccion.id)
        if clave in self.items:
            return ResultadoDeSolicitud.YA_EXISTIA
        self.items[clave] = transaccion
        self.escrituras += 1
        return ResultadoDeSolicitud.CREADA

    def listar_mes(self, usuario_id: str, mes: Mes, *, limite: int) -> list[Transaccion]:
        # Como un Query por prefijo de SK hacia atrás: orden descendente por (fecha, id), y
        # para al llegar al límite.
        del_mes = [
            t
            for (usuario, fecha, _), t in sorted(self.items.items(), key=lambda par: par[0])
            if usuario == usuario_id and mes.contiene(fecha)
        ]
        return list(reversed(del_mes))[:limite]

    def _comprobar_version(self, clave: Clave, version_esperada: int) -> None:
        actual = self.items.get(clave)
        if actual is None:
            raise TransaccionNoEncontrada()
        if actual.version != version_esperada:
            raise VersionDistinta()
