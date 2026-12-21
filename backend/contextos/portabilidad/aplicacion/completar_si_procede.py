"""Caso de uso: cerrar la importación cuando han llegado los resultados de las cuatro partes.

CONFIRMADA → COMPLETADA (condicional) y borra las partes `.import.json` (si falla, el ciclo de
vida las borra a 1 día). Repetirlo no es un error.
"""

from __future__ import annotations

from contextos.portabilidad.aplicacion.almacen_de_portabilidad import AlmacenDePortabilidad
from contextos.portabilidad.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.portabilidad.dominio.importacion_completa import Estado


class CompletarSiProcede:
    def __init__(
        self, importaciones: RepositorioDeImportaciones, almacen: AlmacenDePortabilidad
    ) -> None:
        self._importaciones = importaciones
        self._almacen = almacen

    def ejecutar(self, usuario_id: str, id_: str) -> None:
        importacion = self._importaciones.obtener(usuario_id, id_)
        if importacion is None or importacion.estado is not Estado.CONFIRMADA:
            return
        if not importacion.completa:
            return
        if self._importaciones.completar(usuario_id, id_):
            self._almacen.borrar_partes_importadas(usuario_id, id_)
