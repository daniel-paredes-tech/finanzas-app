"""Comportamiento del puerto RepositorioDeUsos (ADR 0018), igual en memoria y en DynamoDB (moto).

La misma batería contra el falso y el real: si el falso se desvía, falla aquí. Además, lo que
solo tiene sentido en DynamoDB: la forma de los ítems, el TTL de las lápidas y que el adaptador
solo toca `USOPLANTILLA#` y `CONTEOUSOS#`.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer
from mypy_boto3_dynamodb.client import DynamoDBClient

from contextos.plantillas.aplicacion.repositorio_usos import (
    ConteoCambiado,
    ConteoGuardado,
    RepositorioDeUsos,
)
from contextos.plantillas.dominio.uso import UsoDePlantilla
from contextos.plantillas.infraestructura.repositorio_usos_dynamodb import (
    ConteoCorrupto,
    RepositorioDeUsosDynamoDB,
)
from tests.unit.plantillas.usos_en_memoria import UsosEnMemoria

TABLA = "finanzas-datos-test"
USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
# Un id que empieza igual que PLANTILLA: el prefijo de la consulta no debe mezclarlos.
PLANTILLA_PARECIDA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d-2"
AHORA = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)
CADUCA = AHORA + timedelta(days=30)


def uso(tx: str = "tx-1", version: int = 1, plantilla: str = PLANTILLA) -> UsoDePlantilla:
    return UsoDePlantilla(id_plantilla=plantilla, id_transaccion=tx, version_tx=version)


@pytest.fixture(params=["memoria", "dynamodb"])
def usos(request: pytest.FixtureRequest) -> RepositorioDeUsos:
    if request.param == "memoria":
        return UsosEnMemoria()
    cliente: DynamoDBClient = request.getfixturevalue("cliente_dynamodb")
    # Páginas de 1 para probar la paginación del recuento y del listado.
    return RepositorioDeUsosDynamoDB(cliente, TABLA, tamano_pagina=1)


# --- Marcas ---------------------------------------------------------------------------------


def test_cuenta_solo_las_marcas_vivas_de_esa_plantilla_y_persona(usos: RepositorioDeUsos) -> None:
    usos.registrar_uso(USUARIO, uso("tx-1"), AHORA)
    usos.registrar_uso(USUARIO, uso("tx-2"), AHORA)
    usos.registrar_uso(USUARIO, uso("tx-3"), AHORA)
    usos.marcar_eliminado(USUARIO, uso("tx-3"), AHORA, CADUCA)
    usos.registrar_uso(USUARIO, uso("tx-4", plantilla=PLANTILLA_PARECIDA), AHORA)
    usos.registrar_uso(OTRO_USUARIO, uso("tx-5"), AHORA)

    assert usos.contar_vivos(USUARIO, PLANTILLA) == 2
    assert usos.contar_vivos(USUARIO, PLANTILLA_PARECIDA) == 1
    assert usos.contar_vivos(OTRO_USUARIO, PLANTILLA) == 1


def test_sin_marcas_cuenta_cero(usos: RepositorioDeUsos) -> None:
    assert usos.contar_vivos(USUARIO, PLANTILLA) == 0


def test_un_alta_repetida_o_atrasada_no_cambia_nada(usos: RepositorioDeUsos) -> None:
    usos.registrar_uso(USUARIO, uso("tx-1", version=2), AHORA)
    usos.registrar_uso(USUARIO, uso("tx-1", version=2), AHORA)
    usos.registrar_uso(USUARIO, uso("tx-1", version=1), AHORA)

    assert usos.contar_vivos(USUARIO, PLANTILLA) == 1


def test_la_lapida_gana_a_un_alta_de_la_misma_version(usos: RepositorioDeUsos) -> None:
    usos.marcar_eliminado(USUARIO, uso("tx-1", version=1), AHORA, CADUCA)
    usos.registrar_uso(USUARIO, uso("tx-1", version=1), AHORA)

    assert usos.contar_vivos(USUARIO, PLANTILLA) == 0


def test_un_alta_de_una_version_mayor_gana_a_la_lapida(usos: RepositorioDeUsos) -> None:
    usos.marcar_eliminado(USUARIO, uso("tx-1", version=1), AHORA, CADUCA)
    usos.registrar_uso(USUARIO, uso("tx-1", version=2), AHORA)

    assert usos.contar_vivos(USUARIO, PLANTILLA) == 1


def test_una_lapida_atrasada_no_borra_una_marca_mas_nueva(usos: RepositorioDeUsos) -> None:
    usos.registrar_uso(USUARIO, uso("tx-1", version=2), AHORA)
    usos.marcar_eliminado(USUARIO, uso("tx-1", version=1), AHORA, CADUCA)

    assert usos.contar_vivos(USUARIO, PLANTILLA) == 1


# --- Contador -------------------------------------------------------------------------------


def test_guardar_y_leer_el_contador(usos: RepositorioDeUsos) -> None:
    assert usos.obtener_conteo(USUARIO, PLANTILLA) is None

    usos.guardar_conteo(USUARIO, PLANTILLA, ConteoGuardado(usos=3, version=1), None, AHORA)
    usos.guardar_conteo(USUARIO, PLANTILLA, ConteoGuardado(usos=2, version=2), 1, AHORA)

    assert usos.obtener_conteo(USUARIO, PLANTILLA) == ConteoGuardado(usos=2, version=2)
    assert usos.obtener_conteo(OTRO_USUARIO, PLANTILLA) is None


def test_el_contador_tiene_bloqueo_optimista(usos: RepositorioDeUsos) -> None:
    usos.guardar_conteo(USUARIO, PLANTILLA, ConteoGuardado(usos=1, version=1), None, AHORA)

    with pytest.raises(ConteoCambiado):
        usos.guardar_conteo(USUARIO, PLANTILLA, ConteoGuardado(usos=5, version=2), 7, AHORA)
    with pytest.raises(ConteoCambiado):  # "no existe" cuando ya existe
        usos.guardar_conteo(USUARIO, PLANTILLA, ConteoGuardado(usos=5, version=1), None, AHORA)

    assert usos.obtener_conteo(USUARIO, PLANTILLA) == ConteoGuardado(usos=1, version=1)


def test_los_conteos_de_una_persona_para_el_listado(usos: RepositorioDeUsos) -> None:
    usos.guardar_conteo(USUARIO, PLANTILLA, ConteoGuardado(usos=3, version=1), None, AHORA)
    usos.guardar_conteo(USUARIO, PLANTILLA_PARECIDA, ConteoGuardado(usos=0, version=2), None, AHORA)
    usos.guardar_conteo(OTRO_USUARIO, PLANTILLA, ConteoGuardado(usos=9, version=1), None, AHORA)

    assert usos.conteos_del_usuario(USUARIO) == {PLANTILLA: 3, PLANTILLA_PARECIDA: 0}
    assert usos.conteos_del_usuario("sin-nada") == {}


# --- Solo en DynamoDB -----------------------------------------------------------------------


def _items(cliente: DynamoDBClient) -> list[dict[str, Any]]:
    lector = TypeDeserializer()
    return [
        {k: lector.deserialize(v) for k, v in item.items()}
        for item in cliente.scan(TableName=TABLA)["Items"]
    ]


def test_forma_de_los_items(cliente_dynamodb: DynamoDBClient) -> None:
    usos = RepositorioDeUsosDynamoDB(cliente_dynamodb, TABLA)
    usos.registrar_uso(USUARIO, uso("tx-1", version=2), AHORA)
    usos.marcar_eliminado(USUARIO, uso("tx-2"), AHORA, CADUCA)
    usos.guardar_conteo(USUARIO, PLANTILLA, ConteoGuardado(usos=1, version=1), None, AHORA)

    por_sk = {item["SK"]: item for item in _items(cliente_dynamodb)}

    assert por_sk[f"USOPLANTILLA#{PLANTILLA}#tx-1"] == {
        "PK": f"USER#{USUARIO}",
        "SK": f"USOPLANTILLA#{PLANTILLA}#tx-1",
        "tipoEntidad": "UsoPlantilla",
        "schemaVersion": 1,
        "idPlantilla": PLANTILLA,
        "idTransaccion": "tx-1",
        "versionTx": 2,
        "actualizadoEn": "2026-12-07T10:00:00Z",
    }
    lapida = por_sk[f"USOPLANTILLA#{PLANTILLA}#tx-2"]
    assert lapida["eliminada"] is True
    assert lapida["expiraEn"] == int(CADUCA.timestamp())
    assert por_sk[f"CONTEOUSOS#{PLANTILLA}"] == {
        "PK": f"USER#{USUARIO}",
        "SK": f"CONTEOUSOS#{PLANTILLA}",
        "tipoEntidad": "ConteoUsos",
        "schemaVersion": 1,
        "idPlantilla": PLANTILLA,
        "usos": 1,
        "version": 1,
        "recalculadoEn": "2026-12-07T10:00:00Z",
    }


def test_el_adaptador_solo_escribe_marcas_y_contadores(cliente_dynamodb: DynamoDBClient) -> None:
    """El rol de la Lambda puede escribir en todo `USER#*` (ADR 0018): lo limita el código."""
    usos = RepositorioDeUsosDynamoDB(cliente_dynamodb, TABLA)
    usos.registrar_uso(USUARIO, uso("tx-1"), AHORA)
    usos.marcar_eliminado(USUARIO, uso("tx-2"), AHORA, CADUCA)
    usos.guardar_conteo(USUARIO, PLANTILLA, ConteoGuardado(usos=1, version=1), None, AHORA)

    assert all(
        str(item["SK"]).startswith(("USOPLANTILLA#", "CONTEOUSOS#"))
        for item in _items(cliente_dynamodb)
    )


# --- Versiones de esquema (CLAUDE.md 3.4, revisión A-B2) ------------------------------------


def _cambiar_version(cliente: DynamoDBClient, version: int | None) -> None:
    clave = {"PK": {"S": f"USER#{USUARIO}"}, "SK": {"S": f"CONTEOUSOS#{PLANTILLA}"}}
    if version is None:
        cliente.update_item(TableName=TABLA, Key=clave, UpdateExpression="REMOVE schemaVersion")
    else:
        cliente.update_item(
            TableName=TABLA,
            Key=clave,
            UpdateExpression="SET schemaVersion = :v",
            ExpressionAttributeValues={":v": {"N": str(version)}},
        )


@pytest.mark.parametrize("version", [None, 2])
def test_un_contador_sin_version_o_de_una_futura_no_se_lee(
    cliente_dynamodb: DynamoDBClient, version: int | None
) -> None:
    usos = RepositorioDeUsosDynamoDB(cliente_dynamodb, TABLA)
    usos.guardar_conteo(USUARIO, PLANTILLA, ConteoGuardado(usos=3, version=1), None, AHORA)
    assert usos.conteos_del_usuario(USUARIO) == {PLANTILLA: 3}  # la versión actual, sí
    _cambiar_version(cliente_dynamodb, version)

    with pytest.raises(ConteoCorrupto):
        usos.obtener_conteo(USUARIO, PLANTILLA)
    with pytest.raises(ConteoCorrupto):
        usos.conteos_del_usuario(USUARIO)
