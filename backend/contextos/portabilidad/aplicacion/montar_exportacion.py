"""Caso de uso: montar el ZIP cuando están las cuatro partes (plan 3.1 y 3.6; ADR 0036).

Cada parte que llega al bucket lo dispara. Si la exportación ya no está PREPARANDO o falta alguna
parte, no hace nada: la llegada de la última lo volverá a disparar. Sin bloqueo: dos montadoras a
la vez escriben los mismos bytes (el montaje es determinista) y la transición a LISTA es
condicional, así que solo una gana; la otra termina sin error. La que gana borra las partes (si
falla, el ciclo de vida del bucket las borra a 1 día).
"""

from __future__ import annotations

import json
from typing import Any

from contextos.portabilidad.aplicacion.almacen_de_portabilidad import AlmacenDePortabilidad
from contextos.portabilidad.aplicacion.reloj import Reloj
from contextos.portabilidad.aplicacion.repositorio_exportaciones import RepositorioDeExportaciones
from contextos.portabilidad.dominio.errores import ParteNoValida
from contextos.portabilidad.dominio.exportacion import Estado
from contextos.portabilidad.dominio.montaje import montar_zip
from contextos.portabilidad.dominio.partes import PARTES, partes_completas
from contextos.portabilidad.dominio.recuento import Recuento

PREFIJO_MOTIVO = "parte-no-valida"


class MontarExportacion:
    def __init__(
        self,
        exportaciones: RepositorioDeExportaciones,
        almacen: AlmacenDePortabilidad,
        reloj: Reloj,
    ) -> None:
        self._exportaciones = exportaciones
        self._almacen = almacen
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_: str) -> None:
        exportacion = self._exportaciones.obtener(usuario_id, id_)
        if exportacion is None or exportacion.estado is not Estado.PREPARANDO:
            return
        presentes = self._almacen.partes_presentes(usuario_id, id_)
        if not partes_completas(exportacion.partes_esperadas, presentes):
            return
        partes: dict[str, Any] = {}
        for contexto in PARTES:
            contenido = self._almacen.leer_parte_exportada(usuario_id, id_, contexto)
            if contenido is None:
                return  # otra montadora acaba de borrarlas: ya ha terminado
            partes[contexto] = _cargar(contenido)
        try:
            contenido_zip = montar_zip(partes, exportacion.creada_en)
        except ParteNoValida as error:
            motivo = f"{PREFIJO_MOTIVO}-{error.contexto}"
            self._exportaciones.marcar_fallida(usuario_id, id_, motivo)
            return
        self._almacen.escribir_zip(usuario_id, id_, contenido_zip)
        recuento = Recuento(*(len(partes[contexto][contexto]) for contexto in PARTES))
        ahora = self._reloj()
        if self._exportaciones.marcar_lista(usuario_id, id_, ahora, recuento, len(contenido_zip)):
            self._almacen.borrar_partes_exportadas(usuario_id, id_)


def _cargar(contenido: bytes) -> Any:
    """El JSON de una parte, o None si no lo es (el montaje lo rechaza con su contexto)."""
    try:
        return json.loads(contenido)
    except (ValueError, RecursionError):
        return None
