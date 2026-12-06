"""Lo propio de los adaptadores de DynamoDB de informes: formato, lápidas, ítems que tocan,
ítems corruptos, paginación y reintentos de botocore."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from mypy_boto3_dynamodb.client import DynamoDBClient

from contextos.informes.aplicacion.repositorio_resumenes import ResumenGuardado
from contextos.informes.dominio.movimiento import Naturaleza, TipoMovimiento
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.infraestructura.item_copia import CopiaCorrupta
from contextos.informes.infraestructura.item_resumen import ResumenCorrupto
from contextos.informes.infraestructura.repositorio_copias_dynamodb import (
    RepositorioDeCopiasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_resumenes_dynamodb import (
    RepositorioDeResumenesDynamoDB,
)
from tests.unit.informes.falsos import AHORA, DICIEMBRE, USUARIO, movimiento

TABLA = "finanzas-datos-test"


def todos(cliente: DynamoDBClient) -> list[dict[str, Any]]:
    deserializador = TypeDeserializer()
    return [
        {k: deserializador.deserialize(v) for k, v in item.items()}
        for item in cliente.scan(TableName=TABLA)["Items"]
    ]


def guardar_en_crudo(cliente: DynamoDBClient, item: dict[str, Any]) -> None:
    serializador = TypeSerializer()
    cliente.put_item(TableName=TABLA, Item={k: serializador.serialize(v) for k, v in item.items()})


def test_formato_de_la_copia(cliente_dynamodb: DynamoDBClient) -> None:
    RepositorioDeCopiasDynamoDB(cliente_dynamodb, TABLA).guardar(USUARIO, movimiento(), AHORA)

    assert todos(cliente_dynamodb) == [
        {
            "PK": f"USER#{USUARIO}",
            "SK": "INFTX#2026-12#tx-1",
            "tipoEntidad": "CopiaTransaccion",
            "schemaVersion": 1,
            "creadoEn": "2026-12-03T10:00:00Z",
            "actualizadoEn": "2026-12-03T10:00:00Z",
            "versionTx": 1,
            "fecha": "2026-12-03",
            "tipo": "GASTO",
            "importeCentimos": 1250,
            "categoria": "RESTAURANTES",
            "metodoPago": "TARJETA",
            "naturalezaGasto": "VARIABLE",
        }
    ]


def test_la_lapida_no_guarda_importes(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeCopiasDynamoDB(cliente_dynamodb, TABLA)
    repositorio.guardar(USUARIO, movimiento(), AHORA)

    repositorio.marcar_eliminado(USUARIO, movimiento(), AHORA, AHORA + timedelta(days=30))

    (lapida,) = todos(cliente_dynamodb)
    assert lapida["eliminada"] is True
    assert lapida["expiraEn"] == int((AHORA + timedelta(days=30)).timestamp())
    for atributo in ("importeCentimos", "categoria", "metodoPago", "tipo", "fecha"):
        assert atributo not in lapida


def test_un_ingreso_no_guarda_naturaleza(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeCopiasDynamoDB(cliente_dynamodb, TABLA)
    ingreso = movimiento(tipo=TipoMovimiento.INGRESO, categoria="NOMINA")

    repositorio.guardar(USUARIO, ingreso, AHORA)

    assert "naturalezaGasto" not in todos(cliente_dynamodb)[0]
    assert repositorio.movimientos_del_mes(USUARIO, DICIEMBRE) == [ingreso]


def test_solo_escribe_items_inftx_y_summary(cliente_dynamodb: DynamoDBClient) -> None:
    """IAM no limita el prefijo de la SK (ADR 0012): lo garantiza el código."""
    copias = RepositorioDeCopiasDynamoDB(cliente_dynamodb, TABLA)
    copias.guardar(USUARIO, movimiento("a"), AHORA)
    copias.marcar_eliminado(USUARIO, movimiento("b"), AHORA, AHORA)
    RepositorioDeResumenesDynamoDB(cliente_dynamodb, TABLA).guardar(
        USUARIO, ResumenGuardado(ResumenMensual(DICIEMBRE), 1, AHORA, AHORA), None
    )

    claves = sorted(item["SK"].split("#")[0] for item in todos(cliente_dynamodb))
    assert claves == ["INFTX", "INFTX", "SUMMARY"]


def test_la_lectura_del_mes_recorre_todas_las_paginas(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeCopiasDynamoDB(cliente_dynamodb, TABLA, tamano_pagina=2)
    for n in range(5):
        repositorio.guardar(USUARIO, movimiento(f"tx-{n}"), AHORA)
    repositorio.marcar_eliminado(USUARIO, movimiento("tx-2"), AHORA, AHORA)

    ids = sorted(m.id for m in repositorio.movimientos_del_mes(USUARIO, DICIEMBRE))

    assert ids == ["tx-0", "tx-1", "tx-3", "tx-4"]


@pytest.mark.parametrize(
    "cambio",
    [
        pytest.param({"importeCentimos": Decimal("12.5")}, id="importe-con-decimales"),
        pytest.param({"schemaVersion": 9}, id="version-futura"),
        pytest.param({"SK": "INFTX#2026-12#otro#mas"}, id="sk-incoherente"),
        pytest.param({"tipo": "PRESTAMO"}, id="tipo-desconocido"),
    ],
)
def test_una_copia_corrupta_es_un_error_sin_valores(
    cliente_dynamodb: DynamoDBClient, cambio: dict[str, Any]
) -> None:
    repositorio = RepositorioDeCopiasDynamoDB(cliente_dynamodb, TABLA)
    repositorio.guardar(USUARIO, movimiento(importe_centimos=987654), AHORA)
    (item,) = todos(cliente_dynamodb)
    guardar_en_crudo(cliente_dynamodb, item | cambio)

    with pytest.raises(CopiaCorrupta) as error:
        repositorio.movimientos_del_mes(USUARIO, DICIEMBRE)

    assert "987654" not in str(error.value) and "12.5" not in str(error.value)


def test_formato_del_resumen(cliente_dynamodb: DynamoDBClient) -> None:
    resumen = ResumenMensual.calcular(
        DICIEMBRE,
        [
            movimiento("a", tipo=TipoMovimiento.INGRESO, importe_centimos=1000, categoria="NOMINA"),
            movimiento("b", importe_centimos=250, naturaleza=Naturaleza.FIJO),
        ],
    )
    RepositorioDeResumenesDynamoDB(cliente_dynamodb, TABLA).guardar(
        USUARIO, ResumenGuardado(resumen, 1, AHORA, AHORA + timedelta(minutes=1)), None
    )

    assert todos(cliente_dynamodb) == [
        {
            "PK": f"USER#{USUARIO}",
            "SK": "SUMMARY#2026-12",
            "tipoEntidad": "ResumenMensual",
            "schemaVersion": 1,
            "version": 1,
            "creadoEn": "2026-12-03T10:00:00Z",
            "actualizadoEn": "2026-12-03T10:01:00Z",
            "recalculadoEn": "2026-12-03T10:01:00Z",
            "mes": "2026-12",
            "ingresos": 1000,
            "gastos": 250,
            "fijos": 250,
            "variables": 0,
            "porCategoria": {"NOMINA": 1000, "RESTAURANTES": 250},
            "porMetodoPago": {"TARJETA": 250},
            "tasaAhorroPuntosBasicos": 7500,
            "numTransacciones": 2,
        }
    ]


def test_sin_ingresos_no_se_guarda_la_tasa(cliente_dynamodb: DynamoDBClient) -> None:
    RepositorioDeResumenesDynamoDB(cliente_dynamodb, TABLA).guardar(
        USUARIO, ResumenGuardado(ResumenMensual(DICIEMBRE), 1, AHORA, AHORA), None
    )

    assert "tasaAhorroPuntosBasicos" not in todos(cliente_dynamodb)[0]


def test_el_reintento_de_una_escritura_ya_aplicada_no_es_un_conflicto(
    cliente_dynamodb: DynamoDBClient,
) -> None:
    """botocore reintenta un PutItem cuya respuesta se perdió: choca con su propia condición."""
    repositorio = RepositorioDeResumenesDynamoDB(cliente_dynamodb, TABLA)
    primero = ResumenGuardado(ResumenMensual(DICIEMBRE), 1, AHORA, AHORA)
    repositorio.guardar(USUARIO, primero, None)
    segundo = ResumenGuardado(ResumenMensual.calcular(DICIEMBRE, [movimiento()]), 2, AHORA, AHORA)
    repositorio.guardar(USUARIO, segundo, 1)

    repositorio.guardar(USUARIO, segundo, 1)  # la misma escritura otra vez

    assert repositorio.obtener(USUARIO, DICIEMBRE) == segundo


def test_un_resumen_corrupto_es_un_error(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeResumenesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.guardar(USUARIO, ResumenGuardado(ResumenMensual(DICIEMBRE), 1, AHORA, AHORA), None)
    (item,) = todos(cliente_dynamodb)
    guardar_en_crudo(cliente_dynamodb, item | {"porCategoria": {"OCIO": Decimal("1.5")}})

    with pytest.raises(ResumenCorrupto):
        repositorio.obtener(USUARIO, DICIEMBRE)


def test_las_lecturas_del_recalculo_son_consistentes(cliente_dynamodb: DynamoDBClient) -> None:
    """moto siempre lee lo último, así que se comprueba lo que se pide a DynamoDB: sin
    ConsistentRead, el recálculo podría no ver la copia que acaba de escribir su propio evento."""
    peticiones: list[tuple[str, dict[str, Any]]] = []

    def anotar(params: dict[str, Any], model: Any, **_: Any) -> None:
        peticiones.append((model.name, params))

    cliente_dynamodb.meta.events.register("provide-client-params.dynamodb.*", anotar)
    RepositorioDeCopiasDynamoDB(cliente_dynamodb, TABLA).movimientos_del_mes(USUARIO, DICIEMBRE)
    RepositorioDeResumenesDynamoDB(cliente_dynamodb, TABLA).obtener(USUARIO, DICIEMBRE)

    assert [(nombre, p.get("ConsistentRead")) for nombre, p in peticiones] == [
        ("Query", True),
        ("GetItem", True),
    ]
