"""Recurrente: un movimiento que se crea solo cada mes (docs/producto.md, 10; ADR 0023).

Crear la transacción no es cosa de este contexto: el ejecutor marca `ultimo_mes_generado` y de
esa marca sale (outbox) el evento `TransaccionSolicitada` que consume transacciones (ADR 0005).

`ultimo_mes_generado` y `ultima_fecha_generada` los escribe el ejecutor, nunca la persona:
editar los conserva, así que cambiar `dia_del_mes` después de generado el mes no lo duplica.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from compartido.ids import es_uuid_v4
from compartido.mes import Mes
from contextos.recurrentes.dominio.datos_recurrente import DatosRecurrente
from contextos.recurrentes.dominio.errores import ErrorDeCampo, RecurrenteInvalido

# Protección contra el abuso, como las plantillas: límite blando (ADR 0023).
MAX_RECURRENTES_POR_USUARIO = 30


@dataclass(frozen=True, slots=True)
class Recurrente:
    id: str
    datos: DatosRecurrente
    ultimo_mes_generado: Mes | None
    ultima_fecha_generada: date | None
    version: int
    creado_en: datetime
    actualizado_en: datetime

    def __post_init__(self) -> None:
        errores: list[ErrorDeCampo] = []
        if not isinstance(self.id, str) or not es_uuid_v4(self.id):
            errores.append(ErrorDeCampo("id", "Debe ser un UUID v4 en minúsculas."))
        if type(self.version) is not int or self.version < 1:
            errores.append(ErrorDeCampo("version", "Debe ser un entero mayor o igual que 1."))
        if (self.ultimo_mes_generado is None) != (self.ultima_fecha_generada is None):
            errores.append(ErrorDeCampo("ultimo_mes_generado", "Va siempre con su fecha."))
        elif (
            self.ultimo_mes_generado is not None
            and self.ultima_fecha_generada is not None
            and not self.ultimo_mes_generado.contiene(self.ultima_fecha_generada)
        ):
            errores.append(ErrorDeCampo("ultima_fecha_generada", "No es de ese mes."))
        instantes = (("creado_en", self.creado_en), ("actualizado_en", self.actualizado_en))
        for campo, instante in instantes:
            if instante.utcoffset() != timedelta(0):
                errores.append(ErrorDeCampo(campo, "Debe estar en UTC."))
        if not errores and self.actualizado_en < self.creado_en:
            errores.append(ErrorDeCampo("actualizado_en", "No puede ser anterior a creado_en."))
        if errores:
            raise RecurrenteInvalido(tuple(errores))

    @classmethod
    def crear(cls, id_: str, datos: DatosRecurrente, ahora: datetime) -> Recurrente:
        """Uno nuevo: versión 1 y ningún mes generado. El `id` lo genera el cliente."""
        return cls(id_, datos, None, None, 1, ahora, ahora)

    def editar(self, datos: DatosRecurrente, ahora: datetime) -> Recurrente:
        """Los datos nuevos y la versión siguiente. Conserva el id, la creación y la marca."""
        return replace(self, datos=datos, version=self.version + 1, actualizado_en=ahora)
