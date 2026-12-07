"""Marca de borrado y creación de solicitudes (ADR 0020, D4), igual en memoria y en DynamoDB."""

from datetime import date
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer
from mypy_boto3_dynamodb.client import DynamoDBClient

from contextos.transacciones.aplicacion.repositorio import (
    RepositorioDeTransacciones,
    ResultadoDeSolicitud,
)
from contextos.transacciones.dominio.errores import TransaccionNoEncontrada, VersionDistinta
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
    assert repositorio.crear_solicitada(USUARIO, solicitada()) is ResultadoDeSolicitud.YA_EXISTIA
    assert repositorio.obtener(USUARIO, DIA, ID) == solicitada()


def test_una_solicitud_no_pisa_lo_que_ya_hay(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear_solicitada(USUARIO, solicitada())

    otra = solicitada(nota="OTRA COSA")
    assert repositorio.crear_solicitada(USUARIO, otra) is ResultadoDeSolicitud.YA_EXISTIA
    assert repositorio.obtener(USUARIO, DIA, ID) == solicitada()


def test_borrar_con_marca_impide_recrearla(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear_solicitada(USUARIO, solicitada())

    repositorio.eliminar(USUARIO, DIA, ID, 1, dejar_marca=True)

    assert repositorio.obtener(USUARIO, DIA, ID) is None
    resultado = repositorio.crear_solicitada(USUARIO, solicitada())
    assert resultado is ResultadoDeSolicitud.BORRADA_A_PROPOSITO
    assert repositorio.obtener(USUARIO, DIA, ID) is None


def test_borrar_sin_marca_si_deja_recrearla(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear_solicitada(USUARIO, solicitada())
    repositorio.eliminar(USUARIO, DIA, ID, 1)

    assert repositorio.crear_solicitada(USUARIO, solicitada()) is ResultadoDeSolicitud.CREADA


def test_la_marca_es_de_cada_persona(repositorio: RepositorioDeTransacciones) -> None:
    repositorio.crear_solicitada(USUARIO, solicitada())
    repositorio.eliminar(USUARIO, DIA, ID, 1, dejar_marca=True)

    assert repositorio.crear_solicitada(OTRO_USUARIO, solicitada()) is ResultadoDeSolicitud.CREADA


def test_si_el_borrado_falla_no_queda_marca(repositorio: RepositorioDeTransacciones) -> None:
    """La marca y el borrado van juntos (atómicos): sin borrado, sin marca."""
    with pytest.raises(TransaccionNoEncontrada):
        repositorio.eliminar(USUARIO, DIA, ID, 1, dejar_marca=True)
    repositorio.crear_solicitada(USUARIO, solicitada())
    with pytest.raises(VersionDistinta):
        repositorio.eliminar(USUARIO, DIA, ID, 7, dejar_marca=True)

    repositorio.eliminar(USUARIO, DIA, ID, 1)
    assert repositorio.crear_solicitada(USUARIO, solicitada()) is ResultadoDeSolicitud.CREADA


def test_forma_de_la_marca(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear_solicitada(USUARIO, solicitada())
    repositorio.eliminar(USUARIO, DIA, ID, 1, dejar_marca=True)

    lector = TypeDeserializer()
    [marca] = [
        {k: lector.deserialize(v) for k, v in item.items()}
        for item in cliente_dynamodb.scan(TableName=TABLA)["Items"]
    ]
    assert marca["PK"] == f"USER#{USUARIO}"
    assert marca["SK"] == f"TXBORRADA#{ID}"
    assert (marca["tipoEntidad"], marca["schemaVersion"], marca["id"]) == (
        "TransaccionBorrada",
        1,
        ID,
    )
    assert isinstance(marca["borradaEn"], str)
