"""Tests de ListarPlantillas: orden y tope de lectura."""

from contextos.plantillas.aplicacion.crear_plantilla import CrearPlantilla
from contextos.plantillas.aplicacion.listar_plantillas import (
    TOPE_DE_LECTURA,
    ListarPlantillas,
)
from contextos.plantillas.dominio.plantilla import MAX_PLANTILLAS_POR_USUARIO, Plantilla
from tests.unit.plantillas.aplicacion.fabricas import (
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
    id_numero,
)
from tests.unit.plantillas.repositorio_en_memoria import RepositorioEnMemoria


def nombres(plantillas: list[Plantilla]) -> list[str]:
    return [p.datos.nombre for p in plantillas]


def test_por_orden_y_a_igual_orden_por_nombre_sin_mayusculas() -> None:
    repositorio = RepositorioEnMemoria()
    crear = CrearPlantilla(repositorio, RelojFalso())
    # Los ids van al revés que el orden esperado: el repositorio los da por id.
    crear.ejecutar(USUARIO, id_numero(1), datos(nombre="zumo", orden=5))
    crear.ejecutar(USUARIO, id_numero(2), datos(nombre="Bus", orden=5))
    crear.ejecutar(USUARIO, id_numero(3), datos(nombre="Café", orden=0))
    crear.ejecutar(USUARIO, id_numero(4), datos(nombre="ahorro", orden=5))
    crear.ejecutar(OTRO_USUARIO, id_numero(5), datos(nombre="De otro"))

    assert nombres(ListarPlantillas(repositorio).ejecutar(USUARIO)) == [
        "Café",
        "ahorro",
        "Bus",
        "zumo",
    ]


def test_sin_plantillas() -> None:
    assert ListarPlantillas(RepositorioEnMemoria()).ejecutar(USUARIO) == []


def test_el_tope_de_lectura_deja_margen_sobre_el_limite_blando() -> None:
    # El límite de 30 es blando (ADR 0012): dos altas a la vez pueden dejar alguna más. El
    # listado lee hasta 40 para no esconderlas, y nunca más (lectura acotada).
    assert TOPE_DE_LECTURA == 40 > MAX_PLANTILLAS_POR_USUARIO
    repositorio = RepositorioEnMemoria()
    for n in range(TOPE_DE_LECTURA + 5):
        repositorio.items[(USUARIO, id_numero(n))] = Plantilla.crear(
            id_numero(n), datos(), RelojFalso()()
        )

    assert len(ListarPlantillas(repositorio).ejecutar(USUARIO)) == TOPE_DE_LECTURA
