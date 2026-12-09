"""Presupuesto: el límite mensual de gasto de una categoría (docs/producto.md, 9; ADR 0022).

Hay como mucho uno por categoría y usuario: la categoría es su identidad. Lo gastado no vive
aquí: llega con el resumen del mes de informes (`ResumenMensualRecalculado`).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.errores import ErrorDeCampo, PresupuestoInvalido

# El mismo tope que el importe de una transacción (1.000.000,00 €).
MAX_LIMITE_CENTIMOS = 100_000_000


@dataclass(frozen=True, slots=True)
class Presupuesto:
    categoria: CategoriaGasto
    limite_centimos: int
    version: int
    creado_en: datetime
    actualizado_en: datetime

    def __post_init__(self) -> None:
        errores = [
            *_errores_categoria(self.categoria),
            *_errores_limite(self.limite_centimos),
            *_errores_version(self.version),
            *_errores_instante(self.creado_en, "creado_en"),
            *_errores_instante(self.actualizado_en, "actualizado_en"),
        ]
        if not errores and self.actualizado_en < self.creado_en:
            errores.append(ErrorDeCampo("actualizado_en", "No puede ser anterior a creado_en."))
        if errores:
            raise PresupuestoInvalido(tuple(errores))

    @classmethod
    def crear(cls, categoria: CategoriaGasto, limite_centimos: int, ahora: datetime) -> Presupuesto:
        return cls(categoria, limite_centimos, 1, ahora, ahora)

    def cambiar_limite(self, limite_centimos: int, ahora: datetime) -> Presupuesto:
        """El presupuesto con el límite nuevo y la versión siguiente."""
        return replace(
            self, limite_centimos=limite_centimos, version=self.version + 1, actualizado_en=ahora
        )

    def superado_por(self, gastado_centimos: int) -> bool:
        """Superar es pasar del límite: gastar exactamente el límite es cumplirlo."""
        return gastado_centimos > self.limite_centimos


def _errores_categoria(categoria: object) -> list[ErrorDeCampo]:
    if not isinstance(categoria, CategoriaGasto):
        return [ErrorDeCampo("categoria", "Debe ser una categoría de gasto.")]
    return []


def _errores_limite(limite: object) -> list[ErrorDeCampo]:
    # type() y no isinstance(): True no es un importe. Sin el valor en el mensaje.
    if type(limite) is not int or not 1 <= limite <= MAX_LIMITE_CENTIMOS:
        return [
            ErrorDeCampo(
                "limite_centimos",
                f"Debe ser un entero de céntimos entre 1 y {MAX_LIMITE_CENTIMOS}.",
            )
        ]
    return []


def _errores_version(version: object) -> list[ErrorDeCampo]:
    if type(version) is not int or version < 1:
        return [ErrorDeCampo("version", "Debe ser un entero mayor o igual que 1.")]
    return []


def _errores_instante(instante: datetime, campo: str) -> list[ErrorDeCampo]:
    # docs/modelo-datos.md: los instantes van en UTC.
    if instante.utcoffset() != timedelta(0):
        return [ErrorDeCampo(campo, "Debe estar en UTC.")]
    return []
