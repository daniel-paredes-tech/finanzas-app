"""Caso de uso: editar una transacción con bloqueo optimista (CLAUDE.md 3.4).

Lee la actual para conservar su `creado_en` y su `origen`, y para saber su fecha. Si la
versión ya no es la esperada, falla sin escribir. Aun así, la escritura es condicional: si
otro dispositivo guarda entre la lectura y la escritura, el repositorio lo detecta.

Si la fecha cambia, el repositorio mueve la transacción (ADR 0002).
"""

from datetime import date

from contextos.transacciones.aplicacion.reloj import Reloj
from contextos.transacciones.aplicacion.repositorio import RepositorioDeTransacciones
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.errores import TransaccionNoEncontrada, VersionDistinta
from contextos.transacciones.dominio.transaccion import Transaccion


class EditarTransaccion:
    def __init__(self, repositorio: RepositorioDeTransacciones, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(
        self,
        usuario_id: str,
        fecha: date,
        id_: str,
        version_esperada: int,
        datos: DatosTransaccion,
    ) -> Transaccion:
        actual = self._repositorio.obtener(usuario_id, fecha, id_)
        if actual is None:
            raise TransaccionNoEncontrada()
        if actual.version != version_esperada:
            raise VersionDistinta()

        editada = actual.editar(datos, self._reloj())
        self._repositorio.guardar_edicion(usuario_id, actual.fecha, editada, version_esperada)
        return editada
