"""Toda lectura de un ítem de importacion pasa por sus upcasters (CLAUDE.md 3.4, revisión A-B2).

Un ítem sin `schemaVersion`, o escrito por un código más nuevo, no se interpreta a ciegas: se
rechaza con `ItemDeImportacionCorrupto` (o `SolicitudCorrupta` en el traductor), sin datos de la
persona en el mensaje.
"""

from datetime import date
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer
from mypy_boto3_dynamodb.client import DynamoDBClient

from compartido.eventos import TipoDeCambio
from contextos.importacion.dominio.extracto import FilaDelExtracto
from contextos.importacion.dominio.huella import Huella
from contextos.importacion.dominio.importacion import Importacion
from contextos.importacion.dominio.solicitud import solicitud_de
from contextos.importacion.infraestructura.esquemas import ItemDeImportacionCorrupto
from contextos.importacion.infraestructura.repositorio_huellas_dynamodb import (
    RepositorioDeHuellasDynamoDB,
)
from contextos.importacion.infraestructura.repositorio_importaciones_dynamodb import (
    RepositorioDeImportacionesDynamoDB,
)
from contextos.importacion.infraestructura.repositorio_solicitudes_dynamodb import (
    RepositorioDeSolicitudesDynamoDB,
)
from contextos.importacion.publicacion.traductor import SolicitudCorrupta, traducir
from tests.unit.importacion.falsos import AHORA, ID, USUARIO

TABLA = "finanzas-datos-test"
HOY = date(2026, 12, 7)
DIA = date(2026, 11, 28)
SOLICITUD = solicitud_de(
    FilaDelExtracto(2, DIA, -2340, "SÚPER", "OTROS_GASTOS"), "IMP-" + "a" * 64, ID
)

# None: el ítem pierde su schemaVersion. 2: lo escribió un código más nuevo que este.
VERSIONES_MALAS = [None, 2]


def _cambiar_version(cliente: DynamoDBClient, prefijo_sk: str, version: int | None) -> None:
    """Cambia `schemaVersion` del único ítem cuya SK empieza por `prefijo_sk`."""
    [item] = [
        i for i in cliente.scan(TableName=TABLA)["Items"] if i["SK"]["S"].startswith(prefijo_sk)
    ]
    clave = {"PK": item["PK"], "SK": item["SK"]}
    if version is None:
        cliente.update_item(TableName=TABLA, Key=clave, UpdateExpression="REMOVE schemaVersion")
    else:
        cliente.update_item(
            TableName=TABLA,
            Key=clave,
            UpdateExpression="SET schemaVersion = :v",
            ExpressionAttributeValues={":v": {"N": str(version)}},
        )


@pytest.mark.parametrize("version", VERSIONES_MALAS)
def test_obtener_una_importacion(cliente_dynamodb: DynamoDBClient, version: int | None) -> None:
    repositorio = RepositorioDeImportacionesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 3)
    _cambiar_version(cliente_dynamodb, "IMPORT#", version)

    with pytest.raises(ItemDeImportacionCorrupto) as error:
        repositorio.obtener(USUARIO, ID)
    assert ID not in str(error.value)


@pytest.mark.parametrize("version", VERSIONES_MALAS)
def test_la_solicitud_que_ya_habia(cliente_dynamodb: DynamoDBClient, version: int | None) -> None:
    repositorio = RepositorioDeSolicitudesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.registrar(USUARIO, SOLICITUD, AHORA)
    _cambiar_version(cliente_dynamodb, "SOLICITUDTX#", version)

    with pytest.raises(ItemDeImportacionCorrupto):
        repositorio.registrar(USUARIO, SOLICITUD, AHORA)


@pytest.mark.parametrize("version", VERSIONES_MALAS)
def test_las_huellas_parecidas(cliente_dynamodb: DynamoDBClient, version: int | None) -> None:
    repositorio = RepositorioDeHuellasDynamoDB(cliente_dynamodb, TABLA)
    repositorio.registrar(USUARIO, Huella("tx-1", DIA, -1250, 1), AHORA)
    _cambiar_version(cliente_dynamodb, "IMPHUELLA#", version)

    with pytest.raises(ItemDeImportacionCorrupto):
        repositorio.parecidas(USUARIO, DIA, -1250)


def test_una_huella_de_la_version_actual_se_lee(cliente_dynamodb: DynamoDBClient) -> None:
    """La proyección trae tipoEntidad y schemaVersion: sin ellos, los upcasters fallarían."""
    repositorio = RepositorioDeHuellasDynamoDB(cliente_dynamodb, TABLA)
    repositorio.registrar(USUARIO, Huella("tx-1", DIA, -1250, 1), AHORA)

    assert repositorio.parecidas(USUARIO, DIA, -1250) == ["tx-1"]


@pytest.mark.parametrize("version", VERSIONES_MALAS)
def test_el_traductor(cliente_dynamodb: DynamoDBClient, version: int | None) -> None:
    RepositorioDeSolicitudesDynamoDB(cliente_dynamodb, TABLA).registrar(USUARIO, SOLICITUD, AHORA)
    lector = TypeDeserializer()
    [crudo] = cliente_dynamodb.scan(TableName=TABLA)["Items"]
    imagen: dict[str, Any] = {k: lector.deserialize(v) for k, v in crudo.items()}
    assert traducir(TipoDeCambio.INSERT, imagen, None) is not None

    if version is None:
        del imagen["schemaVersion"]
    else:
        imagen["schemaVersion"] = version
    with pytest.raises(SolicitudCorrupta):
        traducir(TipoDeCambio.INSERT, imagen, None)


def test_un_valor_corrupto_no_sale_en_el_error(cliente_dynamodb: DynamoDBClient) -> None:
    """Sec R3: el mensaje de `Estado(...)` llevaría el valor leído; solo sale la clase."""
    repositorio = RepositorioDeImportacionesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear_con_cupo(USUARIO, Importacion.nueva(ID, AHORA), HOY, 3)
    cliente_dynamodb.update_item(
        TableName=TABLA,
        Key={"PK": {"S": f"USER#{USUARIO}"}, "SK": {"S": f"IMPORT#{ID}"}},
        UpdateExpression="SET estado = :e",
        ExpressionAttributeValues={":e": {"S": "VALOR-PRIVADO"}},
    )

    with pytest.raises(ItemDeImportacionCorrupto) as error:
        repositorio.obtener(USUARIO, ID)
    assert "VALOR-PRIVADO" not in str(error.value)
