"""Puerto del repositorio de transacciones: lo que los casos de uso necesitan guardar y leer.

Es una interfaz (`Protocol`), no una implementación: el adaptador de DynamoDB vive en
`infraestructura/` y los tests usan uno en memoria. Cambiar de base de datos = escribir otro
adaptador que cumpla este contrato (CLAUDE.md 3.3).

Todas las operaciones reciben el `usuario_id`: una transacción de otra persona es, a todos
los efectos, una que no existe.
"""

from datetime import date
from enum import Enum
from typing import Protocol

from compartido.mes import Mes
from contextos.transacciones.dominio.transaccion import Transaccion


class ResultadoDeSolicitud(Enum):
    """Qué pasó con una transacción pedida por otro contexto (ADR 0005 y 0020)."""

    CREADA = "creada"
    # Ese id ya se pidió antes (hay una guarda TXID#): una solicitud repetida no es un error, y
    # no se crea aunque la persona la haya movido de fecha o borrado.
    YA_PEDIDA = "ya-pedida"


class RepositorioDeTransacciones(Protocol):
    def crear(self, usuario_id: str, transaccion: Transaccion) -> None:
        """Guarda una transacción nueva.

        Lanza `TransaccionYaExiste` si ya hay una con esa fecha e id: crear dos veces no
        duplica (CLAUDE.md 3.5). Si la que hay es **exactamente** esta (un reintento de una
        escritura que ya se aplicó), no es un error.
        """
        ...

    def obtener(self, usuario_id: str, fecha: date, id_: str) -> Transaccion | None:
        """La transacción con esa fecha e id, o None si no existe."""
        ...

    def guardar_edicion(
        self,
        usuario_id: str,
        fecha_anterior: date,
        transaccion: Transaccion,
        version_esperada: int,
    ) -> None:
        """Sustituye la transacción guardada en `fecha_anterior` por `transaccion`.

        Solo si la guardada sigue en `version_esperada` (bloqueo optimista). Si la fecha
        cambia, la mueve de forma atómica: la vieja desaparece y la nueva aparece (ADR 0002).

        Lanza `TransaccionNoEncontrada`, `VersionDistinta` (también si otra escritura está
        en curso sobre el mismo ítem) o, si al moverla la ruta nueva ya está ocupada,
        `TransaccionYaExiste`. Si lo guardado ya es **exactamente** `transaccion` (un
        reintento de una edición ya aplicada), no es un error.
        """
        ...

    def eliminar(
        self,
        usuario_id: str,
        fecha: date,
        id_: str,
        version_esperada: int,
    ) -> None:
        """Elimina la transacción si sigue en `version_esperada`.

        Lanza `TransaccionNoEncontrada` o `VersionDistinta`.
        """
        ...

    def crear_solicitada(self, usuario_id: str, transaccion: Transaccion) -> ResultadoDeSolicitud:
        """Crea una transacción pedida por otro contexto solo si su id **nunca** se ha pedido.

        Junto con la transacción, en la misma escritura atómica, deja una guarda permanente del
        id que no depende de la fecha (ADR 0020, E7). Así una solicitud repetida no la duplica
        aunque la persona la haya movido de fecha, editado o borrado. Lo que ya hay no se toca.
        """
        ...

    def listar_mes(self, usuario_id: str, mes: Mes, *, limite: int) -> list[Transaccion]:
        """Como mucho `limite` transacciones del mes, en cualquier orden: las de fecha más
        reciente (dentro del mismo día, las de id mayor, que es el orden de la clave)."""
        ...
