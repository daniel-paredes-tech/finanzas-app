"""Lo que deja cada contexto tras importar su parte: solo recuentos y códigos (plan 3.2)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ResultadoDeParte:
    """Plantillas, presupuestos o recurrentes (`ResultadoDeParte` del contrato)."""

    nuevas: int
    ya_existian: int
    no_importadas: int
    motivos: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ResultadoDeTransacciones:
    """Las transacciones se piden a transacciones, que no informa de vuelta (plan 16)."""

    pedidas: int
    ya_pedidas: int


Resultado = ResultadoDeParte | ResultadoDeTransacciones
