"""La misma batería contra los falsos en memoria y contra DynamoDB (moto): los falsos de los
tests unitarios no pueden comportarse distinto que los adaptadores reales."""

from datetime import date, timedelta

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient

from compartido.mes import Mes
from contextos.informes.aplicacion.repositorio_copias import RepositorioDeCopias
from contextos.informes.aplicacion.repositorio_resumenes import (
    RepositorioDeResumenes,
    ResumenCambiado,
    ResumenGuardado,
)
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.infraestructura.repositorio_copias_dynamodb import (
    RepositorioDeCopiasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_resumenes_dynamodb import (
    RepositorioDeResumenesDynamoDB,
)
from tests.unit.informes.falsos import (
    AHORA,
    DICIEMBRE,
    OTRO_USUARIO,
    USUARIO,
    CopiasEnMemoria,
    ResumenesEnMemoria,
    movimiento,
)

TABLA = "finanzas-datos-test"
EXPIRA = AHORA + timedelta(days=30)


@pytest.fixture(params=["memoria", "dynamodb"])
def copias(request: pytest.FixtureRequest) -> RepositorioDeCopias:
    if request.param == "memoria":
        return CopiasEnMemoria()
    cliente: DynamoDBClient = request.getfixturevalue("cliente_dynamodb")
    return RepositorioDeCopiasDynamoDB(cliente, TABLA)


@pytest.fixture(params=["memoria", "dynamodb"])
def resumenes(request: pytest.FixtureRequest) -> RepositorioDeResumenes:
    if request.param == "memoria":
        return ResumenesEnMemoria()
    cliente: DynamoDBClient = request.getfixturevalue("cliente_dynamodb")
    return RepositorioDeResumenesDynamoDB(cliente, TABLA)


# --- Copias --------------------------------------------------------------------------------


def test_guardar_y_leer_el_mes(copias: RepositorioDeCopias) -> None:
    a, b = movimiento("a"), movimiento("b", importe_centimos=7)
    copias.guardar(USUARIO, a, AHORA)
    copias.guardar(USUARIO, b, AHORA)
    copias.guardar(USUARIO, movimiento("c", fecha=date(2026, 11, 30)), AHORA)
    copias.guardar(OTRO_USUARIO, movimiento("d"), AHORA)

    assert sorted(copias.movimientos_del_mes(USUARIO, DICIEMBRE), key=lambda m: m.id) == [a, b]


def test_una_version_mas_nueva_sustituye_a_la_vieja(copias: RepositorioDeCopias) -> None:
    copias.guardar(USUARIO, movimiento(version=1), AHORA)
    nueva = movimiento(version=2, importe_centimos=999)

    copias.guardar(USUARIO, nueva, AHORA)

    assert copias.movimientos_del_mes(USUARIO, DICIEMBRE) == [nueva]


@pytest.mark.parametrize("version_atrasada", [1, 2])
def test_una_version_igual_o_mas_vieja_no_cambia_nada(
    copias: RepositorioDeCopias, version_atrasada: int
) -> None:
    actual = movimiento(version=2, importe_centimos=999)
    copias.guardar(USUARIO, actual, AHORA)

    copias.guardar(USUARIO, movimiento(version=version_atrasada, importe_centimos=1), AHORA)

    assert copias.movimientos_del_mes(USUARIO, DICIEMBRE) == [actual]


def test_una_lapida_oculta_la_copia(copias: RepositorioDeCopias) -> None:
    copias.guardar(USUARIO, movimiento(version=1), AHORA)

    copias.marcar_eliminado(USUARIO, movimiento(version=1), AHORA, EXPIRA)

    assert copias.movimientos_del_mes(USUARIO, DICIEMBRE) == []


def test_una_alta_atrasada_no_resucita_lo_borrado(copias: RepositorioDeCopias) -> None:
    copias.marcar_eliminado(USUARIO, movimiento(version=2), AHORA, EXPIRA)

    copias.guardar(USUARIO, movimiento(version=1), AHORA)
    copias.guardar(USUARIO, movimiento(version=2), AHORA)

    assert copias.movimientos_del_mes(USUARIO, DICIEMBRE) == []


def test_un_borrado_atrasado_no_borra_una_version_mas_nueva(copias: RepositorioDeCopias) -> None:
    nueva = movimiento(version=3)
    copias.guardar(USUARIO, nueva, AHORA)

    copias.marcar_eliminado(USUARIO, movimiento(version=2), AHORA, EXPIRA)

    assert copias.movimientos_del_mes(USUARIO, DICIEMBRE) == [nueva]


# --- Resúmenes -----------------------------------------------------------------------------


def guardado(mes: Mes = DICIEMBRE, version: int = 1, importe: int = 1250) -> ResumenGuardado:
    resumen = ResumenMensual.calcular(
        mes, [movimiento(importe_centimos=importe, fecha=date(mes.anio, mes.numero, 1))]
    )
    return ResumenGuardado(resumen, version, AHORA, AHORA + timedelta(minutes=version))


def test_guardar_y_obtener_un_resumen(resumenes: RepositorioDeResumenes) -> None:
    resumenes.guardar(USUARIO, guardado(), None)

    assert resumenes.obtener(USUARIO, DICIEMBRE) == guardado()
    assert resumenes.obtener(OTRO_USUARIO, DICIEMBRE) is None
    assert resumenes.obtener(USUARIO, Mes(2026, 11)) is None


def test_un_resumen_sin_ingresos_ni_desgloses(resumenes: RepositorioDeResumenes) -> None:
    vacio = ResumenGuardado(ResumenMensual(DICIEMBRE), 1, AHORA, AHORA)

    resumenes.guardar(USUARIO, vacio, None)

    assert resumenes.obtener(USUARIO, DICIEMBRE) == vacio


def test_guardar_con_la_version_esperada(resumenes: RepositorioDeResumenes) -> None:
    resumenes.guardar(USUARIO, guardado(), None)

    resumenes.guardar(USUARIO, guardado(version=2, importe=5), 1)

    assert resumenes.obtener(USUARIO, DICIEMBRE) == guardado(version=2, importe=5)


@pytest.mark.parametrize("esperada", [None, 2])
def test_con_otra_version_es_resumen_cambiado(
    resumenes: RepositorioDeResumenes, esperada: int | None
) -> None:
    resumenes.guardar(USUARIO, guardado(), None)

    with pytest.raises(ResumenCambiado):
        resumenes.guardar(USUARIO, guardado(version=3, importe=5), esperada)

    assert resumenes.obtener(USUARIO, DICIEMBRE) == guardado()


def test_esperar_una_version_de_algo_que_no_existe(resumenes: RepositorioDeResumenes) -> None:
    with pytest.raises(ResumenCambiado):
        resumenes.guardar(USUARIO, guardado(version=2), 1)


def test_listar_un_rango_en_orden(resumenes: RepositorioDeResumenes) -> None:
    for mes in (Mes(2026, 12), Mes(2026, 9), Mes(2027, 1), Mes(2026, 10)):
        resumenes.guardar(USUARIO, guardado(mes), None)
    resumenes.guardar(OTRO_USUARIO, guardado(Mes(2026, 11)), None)

    listados = resumenes.listar(USUARIO, Mes(2026, 10), Mes(2026, 12))

    assert [g.resumen.mes for g in listados] == [Mes(2026, 10), Mes(2026, 12)]


def test_una_version_esperada_mas_vieja_que_la_guardada_es_un_conflicto(
    resumenes: RepositorioDeResumenes,
) -> None:
    """Quien leyó la v1 no puede escribir encima de una v2: debe releer."""
    resumenes.guardar(USUARIO, guardado(), None)
    resumenes.guardar(USUARIO, guardado(version=2, importe=5), 1)

    with pytest.raises(ResumenCambiado):
        resumenes.guardar(USUARIO, guardado(version=2, importe=7), 1)

    assert resumenes.obtener(USUARIO, DICIEMBRE) == guardado(version=2, importe=5)
