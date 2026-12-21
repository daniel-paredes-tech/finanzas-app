"""Caso de uso: confirmar una importación en BORRADOR (plan 3.2 y 7.1).

Naturalmente idempotente: una ya CONFIRMADA o COMPLETADA se devuelve tal cual, sin escribir. La
transición es condicional: si otra petición confirma a la vez, se vuelve a leer y se devuelve su
estado. De la escritura sale `ImportacionConfirmada` (outbox) y cada contexto carga su parte.
"""

from __future__ import annotations

from contextos.portabilidad.aplicacion.reloj import Reloj
from contextos.portabilidad.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.portabilidad.dominio.errores import (
    ImportacionNoConfirmable,
    ImportacionNoEncontrada,
    TransicionNoValida,
)
from contextos.portabilidad.dominio.importacion_completa import Estado, ImportacionCompleta

_YA_CONFIRMADA = (Estado.CONFIRMADA, Estado.COMPLETADA)


class ConfirmarImportacion:
    def __init__(self, importaciones: RepositorioDeImportaciones, reloj: Reloj) -> None:
        self._importaciones = importaciones
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_: str) -> ImportacionCompleta:
        ahora = self._reloj()
        importacion = self._leer(usuario_id, id_)
        if importacion.estado in _YA_CONFIRMADA:
            return importacion
        try:
            confirmada = importacion.confirmar(ahora)
        except TransicionNoValida:
            raise ImportacionNoConfirmable("La importación no está en BORRADOR.") from None
        if self._importaciones.confirmar(usuario_id, id_, ahora):
            return confirmada
        # Otra petición se ha adelantado: lo que haya ahora decide.
        actual = self._leer(usuario_id, id_)
        if actual.estado in _YA_CONFIRMADA:
            return actual
        raise ImportacionNoConfirmable("La importación no está en BORRADOR.")

    def _leer(self, usuario_id: str, id_: str) -> ImportacionCompleta:
        importacion = self._importaciones.obtener(usuario_id, id_)
        if importacion is None:
            raise ImportacionNoEncontrada()
        return importacion
