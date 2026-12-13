"""Las copias de los resúmenes y las marcas de envío en DynamoDB (moto), ADR 0026 (D1 a D3).

Cumplen los mismos comportamientos que los dobles de tests/unit/resumen_ia/dobles.py.
"""

from datetime import UTC, datetime
from decimal import Decimal

import pytest
from botocore.exceptions import ClientError
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from compartido.mes import Mes
from contextos.resumen_ia.infraestructura.copias_dynamodb import (
    CopiaCorrupta,
    CopiasDeResumenDynamoDB,
)
from contextos.resumen_ia.infraestructura.marcas_dynamodb import MarcasDeEnvioDynamoDB
from tests.unit.resumen_ia.dobles import (
    DICIEMBRE,
    NOVIEMBRE,
    OCTUBRE,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    cifras,
)

TABLA = "finanzas-datos-test"
AHORA = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)


def copias(cliente: DynamoDBClient, tamano_de_pagina: int = 100) -> CopiasDeResumenDynamoDB:
    return CopiasDeResumenDynamoDB(
        cliente, TABLA, RelojFalso(AHORA), tamano_de_pagina=tamano_de_pagina
    )


# --- Copias -----------------------------------------------------------------------------


def test_guardar_y_obtener(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = copias(cliente_dynamodb)

    assert repositorio.guardar(USUARIO, cifras(), 3) is True

    assert repositorio.obtener(USUARIO, NOVIEMBRE) == cifras()
    assert repositorio.obtener(USUARIO, OCTUBRE) is None
    assert repositorio.obtener(OTRO_USUARIO, NOVIEMBRE) is None


def test_una_tasa_nula_y_un_mes_vacio(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = copias(cliente_dynamodb)
    vacio = cifras(
        ingresos=0, gastos=0, fijos=0, variables=0, por_categoria={}, tasa=None, num_transacciones=0
    )

    repositorio.guardar(USUARIO, vacio, 1)

    assert repositorio.obtener(USUARIO, NOVIEMBRE) == vacio


def test_formato_de_la_copia(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> None:
    copias(cliente_dynamodb).guardar(USUARIO, cifras(), 3)

    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": "RESUMENIACOPIA#2026-11"})[
        "Item"
    ]

    assert item == {
        "PK": f"USER#{USUARIO}",
        "SK": "RESUMENIACOPIA#2026-11",
        # D2: el generador encuentra a quién escribir consultando el GSI1 del mes.
        "GSI1PK": "RESUMENIAMES#2026-11",
        "GSI1SK": f"USER#{USUARIO}",
        "tipoEntidad": "CopiaResumenMensual",
        "schemaVersion": 1,
        "creadoEn": "2026-11-20T10:00:00Z",
        "actualizadoEn": "2026-11-20T10:00:00Z",
        "versionResumen": 3,
        "mes": "2026-11",
        "ingresos": 200000,
        "gastos": 150000,
        "fijos": 90000,
        "variables": 60000,
        "porCategoria": {
            "VIVIENDA": Decimal(80000),
            "ALIMENTACION": Decimal(40000),
            "OCIO": Decimal(20000),
            "TRANSPORTE": Decimal(10000),
        },
        "tasaAhorroPuntosBasicos": 2500,
        "numTransacciones": 12,
        # TTL: el 01/02/2027. Para entonces ya se envió el resumen de noviembre (01/12) y se
        # comparó con él el de diciembre (01/01).
        "expiraEn": int(datetime(2027, 2, 1, tzinfo=UTC).timestamp()),
    }
    assert "porMetodoPago" not in item  # minimización: no hace falta para el resumen


def test_una_version_repetida_o_atrasada_no_escribe(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = copias(cliente_dynamodb)
    repositorio.guardar(USUARIO, cifras(gastos=150000), 5)

    assert repositorio.guardar(USUARIO, cifras(gastos=150000), 5) is False
    assert repositorio.guardar(USUARIO, cifras(gastos=1, fijos=0, variables=1), 4) is False
    assert repositorio.obtener(USUARIO, NOVIEMBRE) == cifras(gastos=150000)


def test_una_version_mayor_sustituye_y_conserva_creado_en(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table
) -> None:
    copias(cliente_dynamodb).guardar(USUARIO, cifras(), 5)
    despues = CopiasDeResumenDynamoDB(
        cliente_dynamodb, TABLA, RelojFalso(datetime(2026, 11, 21, 9, 0, tzinfo=UTC))
    )

    assert despues.guardar(USUARIO, cifras(gastos=160000, variables=70000), 6) is True

    assert despues.obtener(USUARIO, NOVIEMBRE) == cifras(gastos=160000, variables=70000)
    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": "RESUMENIACOPIA#2026-11"})[
        "Item"
    ]
    assert item["creadoEn"] == "2026-11-20T10:00:00Z"
    assert item["actualizadoEn"] == "2026-11-21T09:00:00Z"
    assert item["versionResumen"] == 6


def test_usuarios_del_mes_por_el_gsi_y_con_paginas(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = copias(cliente_dynamodb, tamano_de_pagina=1)
    terceros = [f"{n}0000000-0000-4000-8000-000000000000" for n in range(3)]
    for usuario in [USUARIO, OTRO_USUARIO, *terceros]:
        repositorio.guardar(usuario, cifras(), 1)
    repositorio.guardar(USUARIO, cifras(DICIEMBRE), 1)

    assert sorted(repositorio.usuarios_del_mes(NOVIEMBRE)) == sorted(
        [USUARIO, OTRO_USUARIO, *terceros]
    )
    assert list(repositorio.usuarios_del_mes(DICIEMBRE)) == [USUARIO]
    assert list(repositorio.usuarios_del_mes(Mes(2027, 1))) == []


def test_una_version_de_esquema_desconocida_es_corrupta(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table
) -> None:
    copias(cliente_dynamodb).guardar(USUARIO, cifras(), 1)
    tabla_datos.update_item(
        Key={"PK": f"USER#{USUARIO}", "SK": "RESUMENIACOPIA#2026-11"},
        UpdateExpression="SET schemaVersion = :v",
        ExpressionAttributeValues={":v": 99},
    )

    with pytest.raises(CopiaCorrupta):
        copias(cliente_dynamodb).obtener(USUARIO, NOVIEMBRE)


# --- Marcas -----------------------------------------------------------------------------


def test_marcar_solo_la_primera_vez(cliente_dynamodb: DynamoDBClient) -> None:
    marcas = MarcasDeEnvioDynamoDB(cliente_dynamodb, TABLA, RelojFalso())

    assert marcas.ya_enviado(USUARIO, NOVIEMBRE) is False
    assert marcas.marcar(USUARIO, NOVIEMBRE) is True
    assert marcas.ya_enviado(USUARIO, NOVIEMBRE) is True
    assert marcas.marcar(USUARIO, NOVIEMBRE) is False
    assert marcas.marcar(USUARIO, DICIEMBRE) is True
    assert marcas.marcar(OTRO_USUARIO, NOVIEMBRE) is True


def test_desmarcar_permite_volver_a_marcar(cliente_dynamodb: DynamoDBClient) -> None:
    marcas = MarcasDeEnvioDynamoDB(cliente_dynamodb, TABLA, RelojFalso())
    marcas.marcar(USUARIO, NOVIEMBRE)

    marcas.desmarcar(USUARIO, NOVIEMBRE)
    marcas.desmarcar(USUARIO, NOVIEMBRE)  # idempotente

    assert marcas.ya_enviado(USUARIO, NOVIEMBRE) is False
    assert marcas.marcar(USUARIO, NOVIEMBRE) is True


def test_formato_de_la_marca(cliente_dynamodb: DynamoDBClient, tabla_datos: Table) -> None:
    MarcasDeEnvioDynamoDB(cliente_dynamodb, TABLA, RelojFalso()).marcar(USUARIO, NOVIEMBRE)

    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": "RESUMENIA#2026-11"})["Item"]

    assert item == {
        "PK": f"USER#{USUARIO}",
        "SK": "RESUMENIA#2026-11",
        "tipoEntidad": "MarcaResumenIA",
        "schemaVersion": 1,
        # Se marca **antes** de enviar (D3): es el momento de la marca, no el del envío.
        "creadoEn": "2026-12-01T06:00:00Z",
        "actualizadoEn": "2026-12-01T06:00:00Z",
        "expiraEn": int(datetime(2027, 2, 1, tzinfo=UTC).timestamp()),
    }


def test_desmarcar_solo_borra_una_marca(
    cliente_dynamodb: DynamoDBClient, tabla_datos: Table
) -> None:
    """Defensa frente a un fallo de código (revisión de seguridad, R2): si la clave apuntara a
    otra cosa, `desmarcar` no la borra."""
    clave = {"PK": f"USER#{USUARIO}", "SK": "RESUMENIA#2026-11"}
    tabla_datos.put_item(Item={**clave, "tipoEntidad": "Otro"})

    with pytest.raises(ClientError):
        MarcasDeEnvioDynamoDB(cliente_dynamodb, TABLA, RelojFalso()).desmarcar(USUARIO, NOVIEMBRE)

    assert "Item" in tabla_datos.get_item(Key=clave)
