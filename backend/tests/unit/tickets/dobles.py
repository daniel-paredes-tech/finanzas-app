"""Dobles en memoria de los puertos de tickets.

El repositorio imita las escrituras condicionales. El adaptador de DynamoDB pasa los mismos
tests de comportamiento en tests/integracion/, así que este doble no puede desviarse sin que se
note.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from contextos.tickets.aplicacion.almacen_de_fotos import FotoDemasiadoGrande, UrlDeSubida
from contextos.tickets.aplicacion.extractor import LecturaImposible
from contextos.tickets.dominio.errores import TicketNoEncontrado, TicketYaExiste, VersionDistinta
from contextos.tickets.dominio.lectura import LecturaDeTicket
from contextos.tickets.dominio.ticket import Ticket
from tests.unit.tickets.fabricas import lectura

Clave = tuple[str, str]  # (usuario_id, id)


class TicketsEnMemoria:
    def __init__(self) -> None:
        self.items: dict[Clave, Ticket] = {}
        self.cupos: dict[tuple[str, date], int] = {}
        self.escrituras = 0
        # Para simular una carrera: se ejecuta justo antes de la próxima escritura condicional.
        self.antes_de_escribir: Callable[[], object] | None = None

    def crear_con_cupo(self, usuario_id: str, ticket: Ticket, dia: date, limite: int) -> bool:
        clave = (usuario_id, ticket.id)
        if clave in self.items:
            raise TicketYaExiste()
        if self.cupos.get((usuario_id, dia), 0) >= limite:
            return False
        self.cupos[(usuario_id, dia)] = self.cupos.get((usuario_id, dia), 0) + 1
        self.items[clave] = ticket
        self.escrituras += 1
        return True

    def obtener(self, usuario_id: str, id_: str) -> Ticket | None:
        return self.items.get((usuario_id, id_))

    def guardar(self, usuario_id: str, ticket: Ticket, version_esperada: int) -> None:
        self._carrera()
        clave = (usuario_id, ticket.id)
        if self.items.get(clave) == ticket:
            return
        self._comprobar_version(clave, version_esperada)
        self.items[clave] = ticket
        self.escrituras += 1

    def eliminar(self, usuario_id: str, id_: str, version_esperada: int) -> None:
        clave = (usuario_id, id_)
        self._comprobar_version(clave, version_esperada)
        del self.items[clave]
        self.escrituras += 1

    def listar(self, usuario_id: str, *, limite: int) -> list[Ticket]:
        return [t for (u, _), t in sorted(self.items.items()) if u == usuario_id][:limite]

    def _carrera(self) -> None:
        if self.antes_de_escribir is not None:
            accion, self.antes_de_escribir = self.antes_de_escribir, None
            accion()

    def _comprobar_version(self, clave: Clave, version_esperada: int) -> None:
        actual = self.items.get(clave)
        if actual is None:
            raise TicketNoEncontrado()
        if actual.version != version_esperada:
            raise VersionDistinta()


@dataclass
class AlmacenFalso:
    fotos: dict[str, bytes] = field(default_factory=dict)
    borradas: list[str] = field(default_factory=list)

    def url_de_subida(self, clave: str, tamano_maximo: int, ahora: datetime) -> UrlDeSubida:
        return UrlDeSubida(
            url="https://almacen.example/",
            campos={"key": clave, "tamano": str(tamano_maximo)},
            caduca_en=ahora + timedelta(minutes=5),
        )

    def leer(self, clave: str, tamano_maximo: int) -> bytes | None:
        foto = self.fotos.get(clave)
        if foto is not None and len(foto) > tamano_maximo:
            raise FotoDemasiadoGrande()
        return foto

    def borrar(self, clave: str) -> None:
        self.borradas.append(clave)
        self.fotos.pop(clave, None)


@dataclass
class ExtractorFalso:
    """Devuelve `respuesta` (o lanza `error`) y apunta qué fotos le llegaron."""

    respuesta: LecturaDeTicket = field(default_factory=lectura)
    error: Exception | None = None
    recibidas: list[bytes] = field(default_factory=list)

    def leer(self, foto: bytes) -> LecturaDeTicket:
        self.recibidas.append(foto)
        if self.error is not None:
            raise self.error
        return self.respuesta


def lectura_imposible() -> LecturaImposible:
    return LecturaImposible("La respuesta no cumple el esquema.")
