"""Transaccion: un gasto o un ingreso de una persona. Entidad inmutable.

Identidad: el `id`, que no cambia nunca, ni siquiera al cambiar la fecha (ADR 0002).
`version` cuenta las ediciones (bloqueo optimista, CLAUDE.md 3.4): empieza en 1 y cada
edición la sube en 1. No confundir con `schemaVersion`, que es la forma del ítem y solo la
conoce el adaptador (ADR 0006).

El dueño (`usuario_id`) no forma parte de la entidad: es parte de la clave, y el repositorio
lo recibe aparte en cada operación.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from compartido.ids import es_uuid_v4
from compartido.mes import Mes
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.errores import ErrorDeCampo, TransaccionInvalida
from contextos.transacciones.dominio.id_determinista import id_cuadra_con_origen
from contextos.transacciones.dominio.origen import Origen

# IDs de otros orígenes (ADR 0005), p. ej. `REC-<id>-<YYYY-MM>` o un SHA-256. Nunca '#':
# separa las partes de la SK (`TX#<fecha>#<id>`).
_ID_SEGURO = re.compile(r"[A-Za-z0-9-]{1,128}")


@dataclass(frozen=True, slots=True)
class Transaccion:
    id: str
    datos: DatosTransaccion
    origen: Origen
    version: int
    creado_en: datetime
    actualizado_en: datetime
    # De qué plantilla, recurrente, ticket o importación viene. None en MANUAL (ADR 0005).
    origen_id: str | None = None

    def __post_init__(self) -> None:
        errores = [
            *_errores_id(self.id, self.origen),
            *_errores_origen_id(self.origen_id, self.origen, self.id),
            *_errores_version(self.version),
            *_errores_instante(self.creado_en, "creado_en"),
            *_errores_instante(self.actualizado_en, "actualizado_en"),
        ]
        if not errores and self.actualizado_en < self.creado_en:
            errores.append(ErrorDeCampo("actualizado_en", "No puede ser anterior a creado_en."))
        if errores:
            raise TransaccionInvalida(tuple(errores))

    @classmethod
    def registrar(
        cls,
        id_: str,
        datos: DatosTransaccion,
        ahora: datetime,
        origen: Origen = Origen.MANUAL,
        origen_id: str | None = None,
    ) -> Transaccion:
        """Una transacción nueva: versión 1. Por defecto, registrada a mano."""
        return cls(
            id=id_,
            datos=datos,
            origen=origen,
            version=1,
            creado_en=ahora,
            actualizado_en=ahora,
            origen_id=origen_id,
        )

    def editar(self, datos: DatosTransaccion, ahora: datetime) -> Transaccion:
        """Devuelve la transacción con los datos nuevos y la versión siguiente.

        Conserva `id`, `origen`, `origen_id` y `creado_en`. Si cambia la fecha, el repositorio
        se encarga de moverla (ADR 0002): para el dominio es una edición más.
        """
        return replace(self, datos=datos, version=self.version + 1, actualizado_en=ahora)

    @property
    def fecha(self) -> date:
        return self.datos.fecha

    @property
    def mes(self) -> Mes:
        return Mes.de_fecha(self.datos.fecha)

    def tiene_etiqueta(self, etiqueta: str) -> bool:
        return etiqueta in self.datos.etiquetas


# Orígenes cuyo id genera el cliente (la API): siempre UUID v4.
_ORIGENES_DEL_CLIENTE = frozenset({Origen.MANUAL, Origen.PLANTILLA, Origen.TICKET})


def _errores_id(id_: object, origen: Origen) -> list[ErrorDeCampo]:
    if not isinstance(id_, str):
        return [ErrorDeCampo("id", "Debe ser un texto.")]
    if origen in _ORIGENES_DEL_CLIENTE and not es_uuid_v4(id_):
        return [ErrorDeCampo("id", "Debe ser un UUID v4 en minúsculas.")]
    if not _ID_SEGURO.fullmatch(id_):
        return [ErrorDeCampo("id", "Solo letras, números y guiones (de 1 a 128).")]
    if not id_cuadra_con_origen(id_, origen):
        return [ErrorDeCampo("id", "Su prefijo no corresponde a este origen (ADR 0020, E7).")]
    return []


def _errores_origen_id(origen_id: object, origen: Origen, id_: object) -> list[ErrorDeCampo]:
    if origen is Origen.MANUAL:
        if origen_id is not None:
            return [ErrorDeCampo("origen_id", "Una transacción manual no tiene origen.")]
        return []
    if not isinstance(origen_id, str):
        return [ErrorDeCampo("origen_id", "Es obligatorio si el origen no es MANUAL.")]
    if origen is Origen.PLANTILLA and not es_uuid_v4(origen_id):
        return [ErrorDeCampo("origen_id", "Debe ser el UUID v4 de la plantilla.")]
    # ADR 0024: la transacción de un ticket lleva el id del ticket. Confirmarlo dos veces (dos
    # dispositivos) choca con el mismo id y no duplica.
    if origen is Origen.TICKET and origen_id != id_:
        return [ErrorDeCampo("origen_id", "Debe ser el id del ticket, igual que el id.")]
    if not _ID_SEGURO.fullmatch(origen_id):
        return [ErrorDeCampo("origen_id", "Solo letras, números y guiones (de 1 a 128).")]
    return []


def _errores_version(version: object) -> list[ErrorDeCampo]:
    # type() y no isinstance(): True no es una versión.
    if type(version) is not int or version < 1:
        return [ErrorDeCampo("version", "Debe ser un entero mayor o igual que 1.")]
    return []


def _errores_instante(instante: datetime, campo: str) -> list[ErrorDeCampo]:
    # docs/modelo-datos.md: los instantes van en UTC. Sin zona horaria serían ambiguos.
    if instante.tzinfo is None or instante.utcoffset() != timedelta(0):
        return [ErrorDeCampo(campo, "Debe ser un instante en UTC.")]
    return []
