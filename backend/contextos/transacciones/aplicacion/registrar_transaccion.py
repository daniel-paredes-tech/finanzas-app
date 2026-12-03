"""Caso de uso: registrar un gasto o un ingreso a mano."""

from contextos.transacciones.aplicacion.reloj import Reloj
from contextos.transacciones.aplicacion.repositorio import RepositorioDeTransacciones
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.transaccion import Transaccion


class RegistrarTransaccion:
    def __init__(self, repositorio: RepositorioDeTransacciones, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_: str, datos: DatosTransaccion) -> Transaccion:
        """El `id` lo genera el cliente. Si ya existe, `TransaccionYaExiste` (no duplica)."""
        transaccion = Transaccion.registrar(id_, datos, self._reloj())
        self._repositorio.crear(usuario_id, transaccion)
        return transaccion
