"""Guarda del ID y creación de solicitudes (ADR 0020, E7), igual en memoria y en DynamoDB.

Una transacción pedida por otro contexto se crea **una sola vez** en toda su vida: ni
repetirla, ni moverla de fecha, ni borrarla deja que una solicitud repetida la vuelva a crear.
"""

from datetime import date
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer
from mypy_boto3_dynamodb.client import DynamoDBClient

from contextos.transacciones.aplicacion.repositorio import (
    RepositorioDeTransacciones,
    ResultadoDeSolicitud,
)
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.repositorio_dynamodb import (
    RepositorioDeTransaccionesDynamoDB,
)
from tests.unit.transacciones.aplicacion.fabricas import INICIO, OTRO_USUARIO, USUARIO, datos
from tests.unit.transacciones.repositorio_en_memoria import RepositorioEnMemoria

TABLA = "finanzas-datos-test"
ID = "IMP-0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0"
IMPORTACION = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
DIA = date(2026, 12, 3)
OTRO_DIA = date(2026, 12, 20)


def solicitada(**cambios: Any) -> Transaccion:
    return Transaccion.registrar(ID, datos(**cambios), INICIO, Origen.IMPORTACION, IMPORTACION)


@pytest.fixture(params=["memoria", "dynamodb"])
def repositorio(request: pytest.FixtureRequest) -> RepositorioDeTransacciones:
    if request.param == "memoria":
        return RepositorioEnMemoria()
    cliente: DynamoDBClient = request.getfixturevalue("cliente_dynamodb")
    return RepositorioDeTransaccionesDynamoDB(cliente, TABLA)


def test_crear_una_solicitud_y_repetirla(repositorio: RepositorioDeTransacciones) -> None:
    assert repositorio.crear_solicitada(USUARIO, solicitada()) is ResultadoDeSolicitud.CREADA
    assert repositorio.crear_solicitada(USUARIO, solicitada()) is ResultadoDeSolicitud.YA_PEDIDA
    assert repositorio.obtener(USUARIO, DIA, ID) == solicitada()


def test_una_solicitud_no_pisa_lo_que_ya_hay(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear_solicitada(USUARIO, solicitada())

    otra = solicitada(nota="OTRA COSA")
    assert repositorio.crear_solicitada(USUARIO, otra) is ResultadoDeSolicitud.YA_PEDIDA
    assert repositorio.obtener(USUARIO, DIA, ID) == solicitada()


def test_moverla_de_fecha_y_repetir_no_la_duplica(
    repositorio: RepositorioDeTransacciones,
) -> None:
    """El fallo A-B1: al moverla, su SK cambia y una repetición ya no la encontraba."""
    original = solicitada()
    repositorio.crear_solicitada(USUARIO, original)
    movida = original.editar(datos(fecha=OTRO_DIA.isoformat()), INICIO)
    repositorio.guardar_edicion(USUARIO, DIA, movida, 1)

    assert repositorio.crear_solicitada(USUARIO, solicitada()) is ResultadoDeSolicitud.YA_PEDIDA
    assert repositorio.obtener(USUARIO, DIA, ID) is None
    assert repositorio.obtener(USUARIO, OTRO_DIA, ID) == movida


def test_borrarla_y_repetir_no_la_recrea(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear_solicitada(USUARIO, solicitada())
    repositorio.eliminar(USUARIO, DIA, ID, 1)

    assert repositorio.crear_solicitada(USUARIO, solicitada()) is ResultadoDeSolicitud.YA_PEDIDA
    assert repositorio.obtener(USUARIO, DIA, ID) is None


def test_la_guarda_es_de_cada_persona(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear_solicitada(USUARIO, solicitada())

    assert repositorio.crear_solicitada(OTRO_USUARIO, solicitada()) is ResultadoDeSolicitud.CREADA


def test_una_transaccion_manual_no_deja_guarda(repositorio: RepositorioDeTransacciones) -> None:
    """La guarda solo la escribe `crear_solicitada`: crear y borrar a mano siguen igual."""
    repositorio.crear(USUARIO, solicitada())
    repositorio.eliminar(USUARIO, DIA, ID, 1)

    assert repositorio.crear_solicitada(USUARIO, solicitada()) is ResultadoDeSolicitud.CREADA


def test_forma_de_la_guarda(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear_solicitada(USUARIO, solicitada())
    repositorio.eliminar(USUARIO, DIA, ID, 1)

    lector = TypeDeserializer()
    [guarda] = [
        {k: lector.deserialize(v) for k, v in item.items()}
        for item in cliente_dynamodb.scan(TableName=TABLA)["Items"]
    ]
    assert guarda["PK"] == f"USER#{USUARIO}"
    assert guarda["SK"] == f"TXID#{ID}"
    assert (guarda["tipoEntidad"], guarda["schemaVersion"], guarda["id"]) == (
        "GuardaDeId",
        1,
        ID,
    )
    assert isinstance(guarda["creadaEn"], str)
