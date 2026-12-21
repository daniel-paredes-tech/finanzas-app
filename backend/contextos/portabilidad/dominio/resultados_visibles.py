"""Lo que la persona ve de cada parte importada: lo del contexto más lo que dejó fuera la
validadora (D10; plan 18.3). Lo almacenado no cambia: esto se calcula al leer."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from contextos.portabilidad.dominio.descartes import Descartes
from contextos.portabilidad.dominio.resultados import Resultado, ResultadoDeTransacciones


@dataclass(frozen=True, slots=True)
class ParteVisible:
    nuevas: int
    ya_existian: int
    no_importadas: int
    motivos: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class TransaccionesVisibles:
    pedidas: int
    ya_pedidas: int
    no_importadas: int
    motivos: tuple[str, ...]


Visible = ParteVisible | TransaccionesVisibles


def combinar_con_descartes(
    resultados: Mapping[str, Resultado],
    descartes: Mapping[str, Descartes],
    contextos: tuple[str, ...],
) -> dict[str, Visible | None]:
    """Una parte cuyo contexto aún no ha terminado sigue en `None`."""
    return {c: _combinar(resultados.get(c), descartes.get(c, Descartes())) for c in contextos}


def _combinar(resultado: Resultado | None, descartes: Descartes) -> Visible | None:
    if resultado is None:
        return None
    if isinstance(resultado, ResultadoDeTransacciones):
        return TransaccionesVisibles(
            resultado.pedidas, resultado.ya_pedidas, descartes.no_validos, descartes.motivos
        )
    motivos = descartes.motivos + tuple(m for m in resultado.motivos if m not in descartes.motivos)
    return ParteVisible(
        resultado.nuevas,
        resultado.ya_existian,
        descartes.no_validos + resultado.no_importadas,
        motivos,
    )
