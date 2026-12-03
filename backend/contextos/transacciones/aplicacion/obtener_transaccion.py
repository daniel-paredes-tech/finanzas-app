"""Caso de uso: obtener una transacción (con su versión, para editarla después)."""

from datetime import date

from contextos.transacciones.aplicacion.repositorio import RepositorioDeTransacciones
from contextos.transacciones.dominio.errores import TransaccionNoEncontrada
from contextos.transacciones.dominio.transaccion import Transaccion


class ObtenerTransaccion:
    def __init__(self, repositorio: RepositorioDeTransacciones) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str, fecha: date, id_: str) -> Transaccion:
        transaccion = self._repositorio.obtener(usuario_id, fecha, id_)
        if transaccion is None:
            raise TransaccionNoEncontrada()
        return transaccion
