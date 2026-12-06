"""Caso de uso: registrar un gasto o un ingreso desde la API (a mano o desde una plantilla)."""

from contextos.transacciones.aplicacion.reloj import Reloj
from contextos.transacciones.aplicacion.repositorio import RepositorioDeTransacciones
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion


class RegistrarTransaccion:
    def __init__(self, repositorio: RepositorioDeTransacciones, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(
        self,
        usuario_id: str,
        id_: str,
        datos: DatosTransaccion,
        origen: Origen = Origen.MANUAL,
        origen_id: str | None = None,
    ) -> Transaccion:
        """El `id` lo genera el cliente. Si ya existe, `TransaccionYaExiste` (no duplica).

        Qué orígenes admite la API lo decide el borde (ADR 0005); el dominio, sus reglas.
        """
        transaccion = Transaccion.registrar(id_, datos, self._reloj(), origen, origen_id)
        self._repositorio.crear(usuario_id, transaccion)
        return transaccion
