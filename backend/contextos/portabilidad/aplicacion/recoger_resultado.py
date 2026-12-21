"""Caso de uso: guardar el resultado de una parte importada (plan 3.2).

Plantillas, presupuestos y recurrentes dejan `<contexto>.resultado.json` en el bucket; su llegada
dispara esto. El primer resultado de cada parte gana: uno repetido no cambia nada.
"""

from __future__ import annotations

import json
from typing import Any

from contextos.portabilidad.aplicacion.almacen_de_portabilidad import AlmacenDePortabilidad
from contextos.portabilidad.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.portabilidad.dominio.resultados import ResultadoDeParte

MOTIVOS = frozenset({"limite-alcanzado", "datos-no-validos", "parte-no-encontrada"})


class ResultadoNoValido(Exception):
    """El resultado no cumple `ResultadoDeParte` del contrato. Sin valores."""


class RecogerResultado:
    def __init__(
        self, importaciones: RepositorioDeImportaciones, almacen: AlmacenDePortabilidad
    ) -> None:
        self._importaciones = importaciones
        self._almacen = almacen

    def ejecutar(self, usuario_id: str, id_: str, contexto: str) -> None:
        contenido = self._almacen.leer_resultado(usuario_id, id_, contexto)
        if contenido is None:
            return
        resultado = _resultado(contenido)
        self._importaciones.guardar_resultado(usuario_id, id_, contexto, resultado)


def _resultado(contenido: bytes) -> ResultadoDeParte:
    try:
        datos: Any = json.loads(contenido)
        motivos = tuple(datos["motivos"])
        if not all(isinstance(m, str) and m in MOTIVOS for m in motivos):
            raise ValueError("Motivo desconocido.")
        return ResultadoDeParte(
            nuevas=_contador(datos["nuevas"]),
            ya_existian=_contador(datos["yaExistian"]),
            no_importadas=_contador(datos["noImportadas"]),
            motivos=motivos,
        )
    except (ValueError, TypeError, KeyError):
        raise ResultadoNoValido("El resultado de la parte no es válido.") from None


def _contador(valor: object) -> int:
    if type(valor) is not int or valor < 0:
        raise ValueError("No es un contador.")
    return valor
