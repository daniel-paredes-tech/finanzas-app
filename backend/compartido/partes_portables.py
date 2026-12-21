"""El sobre de las partes de portabilidad que escriben y leen los contextos dueños (ADR 0036).

Pieza técnica del contrato `contratos/portabilidad/archivo.v1.json` (`Parte*` y
`ResultadoDeParte`), como `compartido/eventos.py` lo es de los eventos: el formato de cada
elemento lo decide su contexto. Vive aquí para que plantillas, presupuestos y recurrentes no se
copien el sobre ni se importen entre sí.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

FORMAT_VERSION = 1
LIMITE_ALCANZADO = "limite-alcanzado"
DATOS_NO_VALIDOS = "datos-no-validos"
PARTE_NO_ENCONTRADA = "parte-no-encontrada"


def parte(contexto: str, elementos: Sequence[dict[str, Any]]) -> bytes:
    """`{"formatVersion": 1, "<contexto>": [...]}` en UTF-8."""
    cuerpo = {"formatVersion": FORMAT_VERSION, contexto: list(elementos)}
    return json.dumps(cuerpo, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def elementos_de(contenido: bytes, contexto: str) -> list[Any]:
    """La lista de una parte. Una parte sin la forma esperada no trae nada que importar."""
    cargado = json.loads(contenido)
    lista = cargado.get(contexto) if isinstance(cargado, dict) else None
    return list(lista) if isinstance(lista, list) else []


@dataclass
class ResultadoEnCurso:
    """Lo que va pasando al importar una parte: el `ResultadoDeParte` del contrato."""

    nuevas: int = 0
    ya_existian: int = 0
    no_importadas: int = 0
    motivos: list[str] = field(default_factory=list)

    def no_importada(self, motivo: str) -> None:
        self.no_importadas += 1
        if motivo not in self.motivos:
            self.motivos.append(motivo)

    def a_json(self) -> bytes:
        return resultado(self.nuevas, self.ya_existian, self.no_importadas, self.motivos)


def resultado(nuevas: int, ya_existian: int, no_importadas: int, motivos: Iterable[str]) -> bytes:
    cuerpo = {
        "formatVersion": FORMAT_VERSION,
        "nuevas": nuevas,
        "yaExistian": ya_existian,
        "noImportadas": no_importadas,
        "motivos": list(motivos),
    }
    return json.dumps(cuerpo, separators=(",", ":")).encode("utf-8")


def sin_parte() -> bytes:
    """El resultado de una parte que ya no está en el bucket (caducó)."""
    return resultado(0, 0, 0, [PARTE_NO_ENCONTRADA])
