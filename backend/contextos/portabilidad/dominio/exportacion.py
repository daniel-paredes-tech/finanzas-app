"""Exportacion: el ZIP con todos los datos de una persona, mientras se prepara (plan 3.4).

PREPARANDO → LISTA (la montadora, con las cuatro partes) o FALLIDA (una parte no cumple su
contrato). Calculados al leer, nunca guardados: FALLIDA si sigue PREPARANDO a los 15 minutos y
CADUCADA a las 24 horas de estar LISTA. Si la montadora termina tarde, gana el estado real.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum

from contextos.portabilidad.dominio.errores import TransicionNoValida
from contextos.portabilidad.dominio.partes import PARTES
from contextos.portabilidad.dominio.recuento import Recuento

PLAZO_DE_PREPARACION = timedelta(minutes=15)
VIDA_DEL_ARCHIVO = timedelta(hours=24)
MOTIVO_PLAZO_VENCIDO = "plazo-vencido"


class Estado(StrEnum):
    PREPARANDO = "PREPARANDO"
    LISTA = "LISTA"
    FALLIDA = "FALLIDA"
    CADUCADA = "CADUCADA"


@dataclass(frozen=True, slots=True)
class Exportacion:
    id: str
    estado: Estado
    creada_en: datetime
    partes_esperadas: tuple[str, ...] = PARTES
    lista_en: datetime | None = None
    recuento: Recuento | None = None
    tamano_bytes: int | None = None
    motivo_fallo: str | None = None

    @classmethod
    def nueva(cls, id_: str, ahora: datetime) -> Exportacion:
        return cls(id=id_, estado=Estado.PREPARANDO, creada_en=ahora)

    def marcar_lista(self, ahora: datetime, recuento: Recuento, tamano_bytes: int) -> Exportacion:
        self._exigir_preparando()
        return replace(
            self, estado=Estado.LISTA, lista_en=ahora, recuento=recuento, tamano_bytes=tamano_bytes
        )

    def marcar_fallida(self, motivo: str) -> Exportacion:
        self._exigir_preparando()
        return replace(self, estado=Estado.FALLIDA, motivo_fallo=motivo)

    def visible_en(self, ahora: datetime) -> Exportacion:
        """La que se muestra: con los plazos aplicados. No modifica esta."""
        if self.estado is Estado.PREPARANDO and ahora >= self.creada_en + PLAZO_DE_PREPARACION:
            return replace(self, estado=Estado.FALLIDA, motivo_fallo=MOTIVO_PLAZO_VENCIDO)
        if (
            self.estado is Estado.LISTA
            and self.lista_en is not None
            and ahora >= self.lista_en + VIDA_DEL_ARCHIVO
        ):
            return replace(self, estado=Estado.CADUCADA)
        return self

    def _exigir_preparando(self) -> None:
        if self.estado is not Estado.PREPARANDO:
            raise TransicionNoValida("Solo se sale de PREPARANDO.")
