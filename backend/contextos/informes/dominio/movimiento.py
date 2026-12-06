"""Un movimiento tal como lo necesita informes: lo mínimo para calcular el resumen.

Informes no copia los catálogos de transacciones (ADR 0017): `categoria` y `metodo_pago` son
textos que solo se agrupan. Sí conoce `tipo` y `naturaleza`, porque cambian el cálculo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from compartido.mes import Mes
from contextos.informes.dominio.errores import MovimientoInvalido

# Lo que llega del contrato del evento: mayúsculas y guion bajo (`OTROS_GASTOS`).
_CODIGO = re.compile(r"[A-Z][A-Z_]{0,39}")
_ID = re.compile(r"[A-Za-z0-9-]{1,128}")
IMPORTE_MAXIMO = 100_000_000


class TipoMovimiento(StrEnum):
    GASTO = "GASTO"
    INGRESO = "INGRESO"


class Naturaleza(StrEnum):
    FIJO = "FIJO"
    VARIABLE = "VARIABLE"


@dataclass(frozen=True, slots=True)
class Movimiento:
    id: str
    fecha: date
    version: int
    tipo: TipoMovimiento
    importe_centimos: int
    categoria: str
    metodo_pago: str
    naturaleza: Naturaleza | None

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not _ID.fullmatch(self.id):
            raise MovimientoInvalido("id no válido.")
        if type(self.version) is not int or self.version < 1:
            raise MovimientoInvalido("version debe ser un entero desde 1.")
        if type(self.importe_centimos) is not int or not (
            1 <= self.importe_centimos <= IMPORTE_MAXIMO
        ):
            raise MovimientoInvalido("importe_centimos fuera de rango.")
        for nombre, valor in (("categoria", self.categoria), ("metodo_pago", self.metodo_pago)):
            if not isinstance(valor, str) or not _CODIGO.fullmatch(valor):
                raise MovimientoInvalido(f"{nombre} no es un código válido.")
        if (self.tipo is TipoMovimiento.GASTO) != (self.naturaleza is not None):
            raise MovimientoInvalido("Un gasto lleva naturaleza y un ingreso no.")

    @property
    def mes(self) -> Mes:
        return Mes.de_fecha(self.fecha)
