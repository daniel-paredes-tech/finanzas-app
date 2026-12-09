"""Caso de uso: editar un recurrente con bloqueo optimista (CLAUDE.md 3.4).

Lee el actual para conservar su `creado_en`. Si la versión ya no es la esperada, falla sin
escribir. Aun así, la escritura es condicional: si otro dispositivo guarda entre la lectura y
la escritura, el repositorio lo detecta.
"""

from contextos.recurrentes.aplicacion.reloj import Reloj
from contextos.recurrentes.aplicacion.repositorio import RepositorioDeRecurrentes
from contextos.recurrentes.dominio.datos_recurrente import DatosRecurrente
from contextos.recurrentes.dominio.errores import RecurrenteNoEncontrado, VersionDistinta
from contextos.recurrentes.dominio.recurrente import Recurrente


class EditarRecurrente:
    def __init__(self, repositorio: RepositorioDeRecurrentes, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(
        self, usuario_id: str, id_: str, version_esperada: int, datos: DatosRecurrente
    ) -> Recurrente:
        actual = self._repositorio.obtener(usuario_id, id_)
        if actual is None:
            raise RecurrenteNoEncontrado()
        if actual.version != version_esperada:
            raise VersionDistinta()

        editado = actual.editar(datos, self._reloj())
        self._repositorio.guardar_edicion(usuario_id, editado, version_esperada)
        return editado
