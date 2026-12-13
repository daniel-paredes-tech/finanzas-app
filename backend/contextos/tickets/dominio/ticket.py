"""Ticket: la foto de una compra que la IA lee y la persona confirma (ADR 0024).

    PROCESANDO ──leido──► PENDIENTE ──confirmar──► CONFIRMADO
        │                                              ▲
        └──fallido──► FALLIDO ──────confirmar──────────┘

Confirmar no crea la transacción: la crea el cliente con `POST /v1/transacciones`
(`origen = TICKET`, ADR 0005) y el ticket se confirma al llegar `TransaccionRegistrada`. Por eso
se confirma desde cualquier estado abierto: la transacción ya existe. CONFIRMADO es definitivo:
un mensaje repetido del procesador no lo cambia. Las transiciones se guardan con la condición
de la versión leída (bloqueo optimista), así que dos a la vez no se pisan.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from compartido.ids import es_uuid_v4
from contextos.tickets.dominio.datos_extraidos import DatosExtraidos
from contextos.tickets.dominio.errores import ErrorDeCampo, TicketInvalido, TransicionNoPermitida

LIMITE_DIARIO = 10  # fotos por persona y día UTC (ADR 0024)
TAMANO_MAXIMO_BYTES = 2 * 1024 * 1024  # 2 MB: una foto comprimida en el navegador ocupa menos
DIAS_DE_VIDA = 30  # el ítem caduca a la vez que la foto (ciclo de vida del bucket)


# Mantenimiento 01 (B2): un ticket que sigue PROCESANDO más de esto se muestra FALLIDO. Cubre lo
# más que puede tardar de verdad: 5 min de validez de la URL de subida + 3 entregas de 6 min de
# la cola `finanzas-tickets-subidos` + margen.
PLAZO_DE_PROCESADO = timedelta(minutes=30)


class Estado(StrEnum):
    PROCESANDO = "PROCESANDO"
    PENDIENTE = "PENDIENTE"
    CONFIRMADO = "CONFIRMADO"
    FALLIDO = "FALLIDO"

    @property
    def abierto(self) -> bool:
        """Los que salen en `GET /v1/tickets`: aún no son un movimiento."""
        return self is not Estado.CONFIRMADO


# Solo PENDIENTE lleva datos siempre; CONFIRMADO, los que tuviera al confirmarse.
_CON_DATOS = frozenset({Estado.PENDIENTE})
_SIN_DATOS = frozenset({Estado.PROCESANDO, Estado.FALLIDO})


class MotivoDeFallo(StrEnum):
    PLAZO_AGOTADO = "PLAZO_AGOTADO"


@dataclass(frozen=True, slots=True)
class EstadoVisible:
    """Lo que se muestra de un ticket: su estado real o, si se atascó, FALLIDO por plazo."""

    estado: Estado
    motivo: MotivoDeFallo | None


@dataclass(frozen=True, slots=True)
class Ticket:
    id: str
    estado: Estado
    datos_extraidos: DatosExtraidos | None
    version: int
    creado_en: datetime
    actualizado_en: datetime

    def __post_init__(self) -> None:
        errores: list[ErrorDeCampo] = []
        if not isinstance(self.id, str) or not es_uuid_v4(self.id):
            errores.append(ErrorDeCampo("id", "Debe ser un UUID v4 en minúsculas."))
        # Como object: los tipos de las anotaciones no se cumplen solos (un ítem corrupto).
        estado: object = self.estado
        datos: object = self.datos_extraidos
        if not isinstance(estado, Estado):
            errores.append(ErrorDeCampo("estado", "No es un estado de la lista."))
        elif estado in _CON_DATOS and datos is None:
            errores.append(ErrorDeCampo("datos_extraidos", "Un ticket leído lleva sus datos."))
        elif estado in _SIN_DATOS and datos is not None:
            errores.append(ErrorDeCampo("datos_extraidos", "Aún no hay datos leídos."))
        if datos is not None and not isinstance(datos, DatosExtraidos):
            errores.append(ErrorDeCampo("datos_extraidos", "No son datos extraídos."))
        if type(self.version) is not int or self.version < 1:
            errores.append(ErrorDeCampo("version", "Debe ser un entero mayor o igual que 1."))
        instantes = (("creado_en", self.creado_en), ("actualizado_en", self.actualizado_en))
        for campo, instante in instantes:
            if instante.utcoffset() != timedelta(0):
                errores.append(ErrorDeCampo(campo, "Debe estar en UTC."))
        if not errores and self.actualizado_en < self.creado_en:
            errores.append(ErrorDeCampo("actualizado_en", "No puede ser anterior a creado_en."))
        if errores:
            raise TicketInvalido(tuple(errores))

    @classmethod
    def crear(cls, id_: str, ahora: datetime) -> Ticket:
        """Uno nuevo, esperando la foto: versión 1. El `id` lo genera el cliente."""
        return cls(id_, Estado.PROCESANDO, None, 1, ahora, ahora)

    def leido(self, datos: DatosExtraidos, ahora: datetime) -> Ticket:
        self._exigir(Estado.PROCESANDO, "leido")
        return self._pasar_a(Estado.PENDIENTE, datos, ahora)

    def fallido(self, ahora: datetime) -> Ticket:
        self._exigir(Estado.PROCESANDO, "fallido")
        return self._pasar_a(Estado.FALLIDO, None, ahora)

    def confirmar(self, ahora: datetime) -> Ticket:
        if not self.estado.abierto:
            raise TransicionNoPermitida(self.estado.value, "confirmar")
        return self._pasar_a(Estado.CONFIRMADO, self.datos_extraidos, ahora)

    def estado_visible(self, ahora: datetime) -> EstadoVisible:
        """El estado que se muestra (mantenimiento 01, B2). No cambia el ticket: si la lectura
        termina después del plazo, el ticket pasa a PENDIENTE como siempre y se ve así."""
        if self.estado is Estado.PROCESANDO and ahora - self.creado_en > PLAZO_DE_PROCESADO:
            return EstadoVisible(Estado.FALLIDO, MotivoDeFallo.PLAZO_AGOTADO)
        return EstadoVisible(self.estado, None)

    @property
    def expira_en(self) -> int:
        """Segundos desde 1970 (TTL de DynamoDB): a los 30 días de crearse, como la foto."""
        return int((self.creado_en + timedelta(days=DIAS_DE_VIDA)).timestamp())

    def _exigir(self, estado: Estado, accion: str) -> None:
        if self.estado is not estado:
            raise TransicionNoPermitida(self.estado.value, accion)

    def _pasar_a(self, estado: Estado, datos: DatosExtraidos | None, ahora: datetime) -> Ticket:
        return replace(
            self,
            estado=estado,
            datos_extraidos=datos,
            version=self.version + 1,
            actualizado_en=ahora,
        )
