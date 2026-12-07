"""Caso de uso: el listado de plantillas con cuántas veces se ha usado cada una (ADR 0018).

Compone el listado de siempre (`ListarPlantillas`, que decide el orden) con los contadores
`CONTEOUSOS#`. El orden **no** cambia por los usos (decisión C1 de la etapa 6): el número se
muestra, pero los botones no se mueven solos. Sin contador, 0. Un contador de una plantilla
borrada se queda en la tabla y no aparece (ADR 0018, punto 5).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from contextos.plantillas.aplicacion.listar_plantillas import ListarPlantillas
from contextos.plantillas.dominio.plantilla import Plantilla


class ConteosDeUsos(Protocol):
    def conteos_del_usuario(self, usuario_id: str) -> dict[str, int]: ...


@dataclass(frozen=True, slots=True)
class PlantillaConUsos:
    plantilla: Plantilla
    usos: int


class ListarPlantillasConUsos:
    def __init__(self, listar: ListarPlantillas, conteos: ConteosDeUsos) -> None:
        self._listar = listar
        self._conteos = conteos

    def ejecutar(self, usuario_id: str) -> list[PlantillaConUsos]:
        conteos = self._conteos.conteos_del_usuario(usuario_id)
        return [
            PlantillaConUsos(p, conteos.get(p.id, 0)) for p in self._listar.ejecutar(usuario_id)
        ]
