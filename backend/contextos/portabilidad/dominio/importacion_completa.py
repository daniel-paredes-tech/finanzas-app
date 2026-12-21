"""ImportacionCompleta: la carga de un archivo de portabilidad en la cuenta (plan 3.4).

ESPERANDO_ARCHIVO → VALIDANDO → BORRADOR o RECHAZADA; BORRADOR → CONFIRMADA (antes de 12 h
desde la validación) → COMPLETADA (con los resultados de las cuatro partes). Calculados al leer:
RECHAZADA si sigue sin validar a los 30 minutos, CADUCADA si sigue BORRADOR pasado el plazo e
INCOMPLETA si sigue CONFIRMADA sin las cuatro partes a los 60 minutos de confirmarse.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum

from contextos.portabilidad.dominio.errores import ImportacionNoConfirmable, TransicionNoValida
from contextos.portabilidad.dominio.partes import PARTES
from contextos.portabilidad.dominio.resultados import Resultado
from contextos.portabilidad.dominio.resultados_visibles import Visible, combinar_con_descartes
from contextos.portabilidad.dominio.resumen import Resumen

TAMANO_MAXIMO_BYTES = 5 * 1024 * 1024  # la subida (plan 8)
PLAZO_DE_VALIDACION = timedelta(minutes=30)
PLAZO_PARA_CONFIRMAR = timedelta(hours=12)
PLAZO_DE_CARGA = timedelta(minutes=60)
MOTIVO_SIN_VALIDAR = "El archivo no ha llegado o no se ha podido comprobar a tiempo."


class Estado(StrEnum):
    ESPERANDO_ARCHIVO = "ESPERANDO_ARCHIVO"
    VALIDANDO = "VALIDANDO"
    BORRADOR = "BORRADOR"
    RECHAZADA = "RECHAZADA"
    CADUCADA = "CADUCADA"
    CONFIRMADA = "CONFIRMADA"
    COMPLETADA = "COMPLETADA"
    INCOMPLETA = "INCOMPLETA"


@dataclass(frozen=True, slots=True)
class ImportacionCompleta:
    id: str
    estado: Estado
    creada_en: datetime
    resumen: Resumen | None = None
    motivo_rechazo: str | None = None
    validada_en: datetime | None = None
    confirmada_en: datetime | None = None
    resultados: Mapping[str, Resultado] = field(default_factory=dict)

    @classmethod
    def nueva(cls, id_: str, ahora: datetime) -> ImportacionCompleta:
        return cls(id=id_, estado=Estado.ESPERANDO_ARCHIVO, creada_en=ahora)

    @property
    def confirmable_hasta(self) -> datetime | None:
        return None if self.validada_en is None else self.validada_en + PLAZO_PARA_CONFIRMAR

    @property
    def completa(self) -> bool:
        return all(parte in self.resultados for parte in PARTES)

    def resultados_visibles(self) -> dict[str, Visible | None]:
        """Cada parte con lo que dejó fuera la validadora sumado (D10; plan 18.3)."""
        descartes = {} if self.resumen is None else self.resumen.descartes
        return combinar_con_descartes(self.resultados, descartes, PARTES)

    def validando(self) -> ImportacionCompleta:
        # VALIDANDO también: la misma notificación de S3 puede llegar dos veces (mismo ETag).
        self._exigir(Estado.ESPERANDO_ARCHIVO, Estado.VALIDANDO)
        return replace(self, estado=Estado.VALIDANDO)

    def a_borrador(self, resumen: Resumen, ahora: datetime) -> ImportacionCompleta:
        self._exigir(Estado.VALIDANDO)
        return replace(self, estado=Estado.BORRADOR, resumen=resumen, validada_en=ahora)

    def rechazar(self, motivo: str) -> ImportacionCompleta:
        self._exigir(Estado.VALIDANDO)
        return replace(self, estado=Estado.RECHAZADA, motivo_rechazo=motivo)

    def confirmar(self, ahora: datetime) -> ImportacionCompleta:
        self._exigir(Estado.BORRADOR)
        hasta = self.confirmable_hasta
        if hasta is None or ahora >= hasta:
            raise ImportacionNoConfirmable("El plazo para confirmar ha terminado.")
        return replace(self, estado=Estado.CONFIRMADA, confirmada_en=ahora)

    def con_resultado(self, contexto: str, resultado: Resultado) -> ImportacionCompleta:
        """El primer resultado de cada parte gana: uno repetido no cambia nada."""
        if contexto not in PARTES:
            raise ValueError("Esa parte no existe.")
        if contexto in self.resultados:
            return self
        return replace(self, resultados={**self.resultados, contexto: resultado})

    def completar(self) -> ImportacionCompleta:
        self._exigir(Estado.CONFIRMADA)
        if not self.completa:
            raise TransicionNoValida("Faltan resultados de alguna parte.")
        return replace(self, estado=Estado.COMPLETADA)

    def visible_en(self, ahora: datetime) -> ImportacionCompleta:
        """La que se muestra: con los plazos aplicados. No modifica esta."""
        if self.estado in (Estado.ESPERANDO_ARCHIVO, Estado.VALIDANDO):
            if ahora >= self.creada_en + PLAZO_DE_VALIDACION:
                return replace(self, estado=Estado.RECHAZADA, motivo_rechazo=MOTIVO_SIN_VALIDAR)
        elif self.estado is Estado.BORRADOR:
            hasta = self.confirmable_hasta
            if hasta is not None and ahora >= hasta:
                return replace(self, estado=Estado.CADUCADA)
        elif self.estado is Estado.CONFIRMADA:
            if self.completa:
                return replace(self, estado=Estado.COMPLETADA)
            if self.confirmada_en is not None and ahora >= self.confirmada_en + PLAZO_DE_CARGA:
                return replace(self, estado=Estado.INCOMPLETA)
        return self

    def _exigir(self, *estados: Estado) -> None:
        if self.estado not in estados:
            raise TransicionNoValida("La importación no está en un estado que lo permita.")
