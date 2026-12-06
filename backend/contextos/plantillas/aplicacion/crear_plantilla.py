"""Caso de uso: crear una plantilla, con un máximo por usuario (ADR 0012).

El máximo es un límite **blando**: se cuentan las que hay y luego se escribe, así que dos
altas a la vez desde dos dispositivos podrían dejar alguna más. Es una protección contra el
abuso, no una regla contable; el listado lee con margen (`TOPE_DE_LECTURA`).
"""

from contextos.plantillas.aplicacion.reloj import Reloj
from contextos.plantillas.aplicacion.repositorio import RepositorioDePlantillas
from contextos.plantillas.dominio.datos_plantilla import DatosPlantilla
from contextos.plantillas.dominio.errores import LimiteDePlantillasAlcanzado
from contextos.plantillas.dominio.plantilla import MAX_PLANTILLAS_POR_USUARIO, Plantilla


class CrearPlantilla:
    def __init__(self, repositorio: RepositorioDePlantillas, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_: str, datos: DatosPlantilla) -> Plantilla:
        """El `id` lo genera el cliente. Si ya existe, `PlantillaYaExiste` (no duplica)."""
        plantilla = Plantilla.crear(id_, datos, self._reloj())
        existentes = self._repositorio.listar(usuario_id, limite=MAX_PLANTILLAS_POR_USUARIO)
        # Si esta ya existe, decide el repositorio (reintento o conflicto), no el límite.
        if len(existentes) >= MAX_PLANTILLAS_POR_USUARIO and all(p.id != id_ for p in existentes):
            raise LimiteDePlantillasAlcanzado()
        self._repositorio.crear(usuario_id, plantilla)
        return plantilla
