"""Comportamiento del puerto RepositorioDePlantillas, igual en memoria y en DynamoDB (moto).

La misma batería contra el falso y el real: si el falso se desvía, falla aquí.
"""

from datetime import timedelta

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient

from contextos.plantillas.aplicacion.repositorio import RepositorioDePlantillas
from contextos.plantillas.dominio.errores import (
    PlantillaNoEncontrada,
    PlantillaYaExiste,
    VersionDistinta,
)
from contextos.plantillas.dominio.plantilla import Plantilla
from contextos.plantillas.infraestructura.repositorio_dynamodb import (
    RepositorioDePlantillasDynamoDB,
)
from tests.unit.plantillas.aplicacion.fabricas import (
    ID,
    INICIO,
    OTRO_ID,
    OTRO_USUARIO,
    USUARIO,
    datos,
    id_numero,
)
from tests.unit.plantillas.repositorio_en_memoria import RepositorioEnMemoria


@pytest.fixture(params=["memoria", "dynamodb"])
def repositorio(request: pytest.FixtureRequest) -> RepositorioDePlantillas:
    if request.param == "memoria":
        return RepositorioEnMemoria()
    cliente: DynamoDBClient = request.getfixturevalue("cliente_dynamodb")
    return RepositorioDePlantillasDynamoDB(cliente, "finanzas-datos-test")


def nueva(id_: str = ID, **cambios: object) -> Plantilla:
    return Plantilla.crear(id_, datos(**cambios), INICIO)


def editada(original: Plantilla, **cambios: object) -> Plantilla:
    return original.editar(datos(**cambios), INICIO + timedelta(minutes=1))


# --- Crear y obtener -------------------------------------------------------------------


def test_crear_y_obtener_devuelve_lo_mismo(repositorio: RepositorioDePlantillas) -> None:
    plantilla = nueva()
    repositorio.crear(USUARIO, plantilla)

    assert repositorio.obtener(USUARIO, ID) == plantilla


def test_sin_importe_ni_metodo_ni_etiquetas(repositorio: RepositorioDePlantillas) -> None:
    plantilla = nueva(importe_centimos=None, metodo_pago=None, etiquetas=[])
    repositorio.crear(USUARIO, plantilla)

    assert repositorio.obtener(USUARIO, ID) == plantilla


def test_un_ingreso(repositorio: RepositorioDePlantillas) -> None:
    plantilla = nueva(tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None)
    repositorio.crear(USUARIO, plantilla)

    assert repositorio.obtener(USUARIO, ID) == plantilla


def test_crear_dos_veces_no_duplica(repositorio: RepositorioDePlantillas) -> None:
    repositorio.crear(USUARIO, nueva())

    with pytest.raises(PlantillaYaExiste):
        repositorio.crear(USUARIO, nueva(nombre="Otra"))

    assert repositorio.obtener(USUARIO, ID) == nueva()


def test_crear_otra_vez_exactamente_la_misma_no_es_error(
    repositorio: RepositorioDePlantillas,
) -> None:
    # Un reintento de boto3 tras perder la respuesta de una escritura que sí se aplicó.
    repositorio.crear(USUARIO, nueva())
    repositorio.crear(USUARIO, nueva())

    assert repositorio.listar(USUARIO, limite=10) == [nueva()]


def test_obtener_lo_que_no_existe_o_es_de_otro(repositorio: RepositorioDePlantillas) -> None:
    repositorio.crear(USUARIO, nueva())

    assert repositorio.obtener(USUARIO, OTRO_ID) is None
    assert repositorio.obtener(OTRO_USUARIO, ID) is None


# --- Editar y eliminar ------------------------------------------------------------------


def test_editar_con_la_version_esperada(repositorio: RepositorioDePlantillas) -> None:
    original = nueva()
    repositorio.crear(USUARIO, original)
    cambiada = editada(original, orden=4)

    repositorio.guardar_edicion(USUARIO, cambiada, 1)

    assert repositorio.obtener(USUARIO, ID) == cambiada


def test_editar_con_una_version_vieja(repositorio: RepositorioDePlantillas) -> None:
    original = nueva()
    repositorio.crear(USUARIO, original)
    primera = editada(original, orden=4)
    repositorio.guardar_edicion(USUARIO, primera, 1)

    with pytest.raises(VersionDistinta):
        repositorio.guardar_edicion(USUARIO, editada(original, orden=9), 1)

    assert repositorio.obtener(USUARIO, ID) == primera


def test_repetir_exactamente_la_misma_edicion_no_es_error(
    repositorio: RepositorioDePlantillas,
) -> None:
    original = nueva()
    repositorio.crear(USUARIO, original)
    cambiada = editada(original, orden=4)
    repositorio.guardar_edicion(USUARIO, cambiada, 1)

    repositorio.guardar_edicion(USUARIO, cambiada, 1)

    assert repositorio.obtener(USUARIO, ID) == cambiada


def test_editar_lo_que_no_existe(repositorio: RepositorioDePlantillas) -> None:
    with pytest.raises(PlantillaNoEncontrada):
        repositorio.guardar_edicion(USUARIO, editada(nueva()), 1)


def test_eliminar(repositorio: RepositorioDePlantillas) -> None:
    repositorio.crear(USUARIO, nueva())

    repositorio.eliminar(USUARIO, ID, 1)

    assert repositorio.obtener(USUARIO, ID) is None


def test_eliminar_con_una_version_vieja(repositorio: RepositorioDePlantillas) -> None:
    repositorio.crear(USUARIO, nueva())

    with pytest.raises(VersionDistinta):
        repositorio.eliminar(USUARIO, ID, 2)

    assert repositorio.obtener(USUARIO, ID) == nueva()


def test_eliminar_lo_que_no_existe(repositorio: RepositorioDePlantillas) -> None:
    with pytest.raises(PlantillaNoEncontrada):
        repositorio.eliminar(USUARIO, ID, 1)


# --- Listar ---------------------------------------------------------------------------------


def test_listar_solo_las_del_usuario(repositorio: RepositorioDePlantillas) -> None:
    repositorio.crear(USUARIO, nueva(ID))
    repositorio.crear(USUARIO, nueva(OTRO_ID))
    repositorio.crear(OTRO_USUARIO, nueva(id_numero(9)))

    assert sorted(p.id for p in repositorio.listar(USUARIO, limite=10)) == sorted([ID, OTRO_ID])


def test_listar_con_limite(repositorio: RepositorioDePlantillas) -> None:
    for n in range(5):
        repositorio.crear(USUARIO, nueva(id_numero(n)))

    assert len(repositorio.listar(USUARIO, limite=3)) == 3


def test_listar_sin_plantillas(repositorio: RepositorioDePlantillas) -> None:
    assert repositorio.listar(USUARIO, limite=10) == []
