"""Plantilla: un movimiento frecuente que se registra con un toque (docs/producto.md, 2).

Registrar desde una plantilla no es cosa de este contexto: el cliente lee la plantilla y pide
la transacción a la API de transacciones con `origen = PLANTILLA` (ADR 0005).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from compartido.ids import es_uuid_v4
from contextos.plantillas.dominio.datos_plantilla import DatosPlantilla
from contextos.plantillas.dominio.errores import ErrorDeCampo, PlantillaInvalida

# Protección contra el abuso, no una regla contable: es un límite blando (ADR 0012).
MAX_PLANTILLAS_POR_USUARIO = 30


@dataclass(frozen=True, slots=True)
class Plantilla:
    id: str
    datos: DatosPlantilla
    version: int
    creado_en: datetime
    actualizado_en: datetime

    def __post_init__(self) -> None:
        errores = [
            *_errores_id(self.id),
            *_errores_version(self.version),
            *_errores_instante(self.creado_en, "creado_en"),
            *_errores_instante(self.actualizado_en, "actualizado_en"),
        ]
        if not errores and self.actualizado_en < self.creado_en:
            errores.append(ErrorDeCampo("actualizado_en", "No puede ser anterior a creado_en."))
        if errores:
            raise PlantillaInvalida(tuple(errores))

    @classmethod
    def crear(cls, id_: str, datos: DatosPlantilla, ahora: datetime) -> Plantilla:
        """Una plantilla nueva: versión 1. El `id` lo genera el cliente (UUID v4)."""
        return cls(id=id_, datos=datos, version=1, creado_en=ahora, actualizado_en=ahora)

    def editar(self, datos: DatosPlantilla, ahora: datetime) -> Plantilla:
        """La plantilla con los datos nuevos y la versión siguiente. Conserva id y creación."""
        return replace(self, datos=datos, version=self.version + 1, actualizado_en=ahora)


def _errores_id(id_: object) -> list[ErrorDeCampo]:
    if not isinstance(id_, str) or not es_uuid_v4(id_):
        return [ErrorDeCampo("id", "Debe ser un UUID v4 en minúsculas.")]
    return []


def _errores_version(version: object) -> list[ErrorDeCampo]:
    # type() y no isinstance(): True no es una versión.
    if type(version) is not int or version < 1:
        return [ErrorDeCampo("version", "Debe ser un entero mayor o igual que 1.")]
    return []


def _errores_instante(instante: datetime, campo: str) -> list[ErrorDeCampo]:
    # docs/modelo-datos.md: los instantes van en UTC. Sin zona horaria serían ambiguos.
    if instante.utcoffset() != timedelta(0):
        return [ErrorDeCampo(campo, "Debe estar en UTC.")]
    return []
