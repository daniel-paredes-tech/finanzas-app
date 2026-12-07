"""Caso de uso: el listado de plantillas con sus usos (ADR 0018). El orden no cambia (C1)."""

from datetime import UTC, datetime

from contextos.plantillas.aplicacion.crear_plantilla import CrearPlantilla
from contextos.plantillas.aplicacion.listar_plantillas import ListarPlantillas
from contextos.plantillas.aplicacion.listar_plantillas_con_usos import ListarPlantillasConUsos
from contextos.plantillas.aplicacion.repositorio_usos import ConteoGuardado
from tests.unit.plantillas.aplicacion.fabricas import (
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
    id_numero,
)
from tests.unit.plantillas.repositorio_en_memoria import RepositorioEnMemoria
from tests.unit.plantillas.usos_en_memoria import UsosEnMemoria

AHORA = datetime(2026, 12, 7, tzinfo=UTC)


def test_une_cada_plantilla_con_su_contador_y_sin_contador_es_cero() -> None:
    repositorio, usos = RepositorioEnMemoria(), UsosEnMemoria()
    crear = CrearPlantilla(repositorio, RelojFalso())
    crear.ejecutar(USUARIO, id_numero(1), datos(nombre="Bus", orden=2))
    crear.ejecutar(USUARIO, id_numero(2), datos(nombre="Café", orden=1))
    usos.guardar_conteo(USUARIO, id_numero(1), ConteoGuardado(usos=9, version=1), None, AHORA)
    usos.guardar_conteo(OTRO_USUARIO, id_numero(2), ConteoGuardado(usos=4, version=1), None, AHORA)

    listado = ListarPlantillasConUsos(ListarPlantillas(repositorio), usos).ejecutar(USUARIO)

    # El de más usos no sube: el orden lo decide `orden`.
    assert [(f.plantilla.datos.nombre, f.usos) for f in listado] == [("Café", 0), ("Bus", 9)]


def test_un_contador_de_una_plantilla_borrada_no_aparece() -> None:
    """ADR 0018, punto 5: los contadores huérfanos se quedan, pero no se muestran."""
    repositorio, usos = RepositorioEnMemoria(), UsosEnMemoria()
    usos.guardar_conteo(USUARIO, id_numero(7), ConteoGuardado(usos=3, version=1), None, AHORA)

    assert ListarPlantillasConUsos(ListarPlantillas(repositorio), usos).ejecutar(USUARIO) == []
