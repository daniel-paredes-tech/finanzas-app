"""Caso de uso: listar las plantillas del usuario, como se ven en la pantalla.

Orden: por `orden` y, a igual orden, por nombre sin distinguir mayúsculas. El `id` desempata
para que el orden sea siempre el mismo. (El contador `usos` llega en la etapa 5, ADR 0012.)
"""

from contextos.plantillas.aplicacion.repositorio import RepositorioDePlantillas
from contextos.plantillas.dominio.plantilla import Plantilla

# Lectura acotada con margen sobre el límite blando de 30 (ADR 0012): si dos altas a la vez
# dejaron alguna más, se siguen viendo y se pueden borrar.
TOPE_DE_LECTURA = 40


class ListarPlantillas:
    def __init__(self, repositorio: RepositorioDePlantillas) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str) -> list[Plantilla]:
        plantillas = self._repositorio.listar(usuario_id, limite=TOPE_DE_LECTURA)
        return sorted(plantillas, key=lambda p: (p.datos.orden, p.datos.nombre.casefold(), p.id))
