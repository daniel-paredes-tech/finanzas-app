"""Caso de uso: eliminar una transacción con bloqueo optimista (CLAUDE.md 3.4).

No lee antes: el repositorio distingue "no existe" de "versión distinta" con la propia
escritura condicional.
"""

from datetime import date

from contextos.transacciones.aplicacion.repositorio import RepositorioDeTransacciones


class EliminarTransaccion:
    def __init__(self, repositorio: RepositorioDeTransacciones) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str, fecha: date, id_: str, version_esperada: int) -> None:
        # Una transacción pedida no se recrea al borrarla: su guarda TXID# sigue (ADR 0020, E7).
        self._repositorio.eliminar(usuario_id, fecha, id_, version_esperada)
