"""Tests de CrearPlantilla."""

import pytest

from contextos.plantillas.aplicacion.crear_plantilla import CrearPlantilla
from contextos.plantillas.dominio.errores import (
    LimiteDePlantillasAlcanzado,
    PlantillaInvalida,
    PlantillaYaExiste,
)
from contextos.plantillas.dominio.plantilla import MAX_PLANTILLAS_POR_USUARIO
from tests.unit.plantillas.aplicacion.fabricas import (
    ID,
    INICIO,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
    id_numero,
)
from tests.unit.plantillas.repositorio_en_memoria import RepositorioEnMemoria


def test_crea_la_version_1_con_la_hora_del_reloj() -> None:
    repositorio = RepositorioEnMemoria()

    plantilla = CrearPlantilla(repositorio, RelojFalso()).ejecutar(USUARIO, ID, datos())

    assert (plantilla.id, plantilla.version, plantilla.creado_en) == (ID, 1, INICIO)
    assert repositorio.obtener(USUARIO, ID) == plantilla


def test_crear_dos_veces_el_mismo_id_no_duplica() -> None:
    repositorio = RepositorioEnMemoria()
    crear = CrearPlantilla(repositorio, RelojFalso())
    crear.ejecutar(USUARIO, ID, datos())

    with pytest.raises(PlantillaYaExiste):
        crear.ejecutar(USUARIO, ID, datos(nombre="Otra"))

    assert len(repositorio.items) == 1


def test_un_id_invalido_no_escribe() -> None:
    repositorio = RepositorioEnMemoria()

    with pytest.raises(PlantillaInvalida):
        CrearPlantilla(repositorio, RelojFalso()).ejecutar(USUARIO, "tpl-1", datos())

    assert repositorio.escrituras == 0


def llenar(repositorio: RepositorioEnMemoria, usuario: str, cuantas: int) -> CrearPlantilla:
    crear = CrearPlantilla(repositorio, RelojFalso())
    for n in range(cuantas):
        crear.ejecutar(usuario, id_numero(n), datos())
    return crear


def test_como_mucho_30_por_usuario() -> None:
    repositorio = RepositorioEnMemoria()
    crear = llenar(repositorio, USUARIO, MAX_PLANTILLAS_POR_USUARIO)

    with pytest.raises(LimiteDePlantillasAlcanzado):
        crear.ejecutar(USUARIO, ID, datos())

    assert len(repositorio.items) == MAX_PLANTILLAS_POR_USUARIO
    # El límite es de cada persona: otra puede crear las suyas.
    crear.ejecutar(OTRO_USUARIO, ID, datos())


def test_con_29_aun_se_puede_crear_una() -> None:
    repositorio = RepositorioEnMemoria()
    crear = llenar(repositorio, USUARIO, MAX_PLANTILLAS_POR_USUARIO - 1)

    crear.ejecutar(USUARIO, ID, datos())

    assert len(repositorio.items) == MAX_PLANTILLAS_POR_USUARIO


def test_con_30_repetir_una_que_ya_existe_no_es_el_limite() -> None:
    # Un reintento de la número 30 debe dar lo mismo que el primer intento, no un 409 de
    # límite: el problema real, si lo hay, es que ya existe.
    repositorio = RepositorioEnMemoria()
    crear = llenar(repositorio, USUARIO, MAX_PLANTILLAS_POR_USUARIO)

    with pytest.raises(PlantillaYaExiste):
        crear.ejecutar(USUARIO, id_numero(0), datos(nombre="Otra"))
