"""Caso de uso: editar una plantilla con bloqueo optimista (CLAUDE.md 3.4).

Lee la actual para conservar su `creado_en`. Si la versión ya no es la esperada, falla sin
escribir. Aun así, la escritura es condicional: si otro dispositivo guarda entre la lectura y
la escritura, el repositorio lo detecta.
"""

from contextos.plantillas.aplicacion.reloj import Reloj
from contextos.plantillas.aplicacion.repositorio import RepositorioDePlantillas
from contextos.plantillas.dominio.datos_plantilla import DatosPlantilla
from contextos.plantillas.dominio.errores import PlantillaNoEncontrada, VersionDistinta
from contextos.plantillas.dominio.plantilla import Plantilla


class EditarPlantilla:
    def __init__(self, repositorio: RepositorioDePlantillas, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(
        self, usuario_id: str, id_: str, version_esperada: int, datos: DatosPlantilla
    ) -> Plantilla:
        actual = self._repositorio.obtener(usuario_id, id_)
        if actual is None:
            raise PlantillaNoEncontrada()
        if actual.version != version_esperada:
            raise VersionDistinta()

        editada = actual.editar(datos, self._reloj())
        self._repositorio.guardar_edicion(usuario_id, editada, version_esperada)
        return editada
