"""Caso de uso: obtener una plantilla (con su versión, para el ETag)."""

from contextos.plantillas.aplicacion.repositorio import RepositorioDePlantillas
from contextos.plantillas.dominio.errores import PlantillaNoEncontrada
from contextos.plantillas.dominio.plantilla import Plantilla


class ObtenerPlantilla:
    def __init__(self, repositorio: RepositorioDePlantillas) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str, id_: str) -> Plantilla:
        plantilla = self._repositorio.obtener(usuario_id, id_)
        if plantilla is None:
            raise PlantillaNoEncontrada()
        return plantilla
