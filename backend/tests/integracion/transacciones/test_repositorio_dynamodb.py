"""Lo propio del adaptador de DynamoDB: formato del ítem, upcasters, ítems corruptos y
paginación. El comportamiento del puerto está en test_repositorio_comportamiento.py."""

from datetime import date, timedelta
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from mypy_boto3_dynamodb.client import DynamoDBClient

from compartido.mes import Mes
from compartido.upcasters import CadenaDeUpcasters
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.item_transaccion import ItemDeTransaccionCorrupto
from contextos.transacciones.infraestructura.repositorio_dynamodb import (
    RepositorioDeTransaccionesDynamoDB,
)
from tests.unit.transacciones.aplicacion.fabricas import ID, INICIO, USUARIO, datos

TABLA = "finanzas-datos-test"
DIA = date(2026, 12, 3)
CLAVE = {"PK": {"S": f"USER#{USUARIO}"}, "SK": {"S": f"TX#2026-12-03#{ID}"}}


def item_guardado(cliente: DynamoDBClient) -> dict[str, Any]:
    respuesta = cliente.get_item(TableName=TABLA, Key=CLAVE, ConsistentRead=True)
    deserializador = TypeDeserializer()
    return {k: deserializador.deserialize(v) for k, v in respuesta["Item"].items()}


def guardar_en_crudo(cliente: DynamoDBClient, item: dict[str, Any]) -> None:
    serializador = TypeSerializer()
    cliente.put_item(TableName=TABLA, Item={k: serializador.serialize(v) for k, v in item.items()})


# --- Formato del ítem ------------------------------------------------------------------------


def test_formato_del_item_de_un_gasto(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear(USUARIO, Transaccion.registrar(ID, datos(nota="Cena"), INICIO))

    assert item_guardado(cliente_dynamodb) == {
        "PK": f"USER#{USUARIO}",
        "SK": f"TX#2026-12-03#{ID}",
        "tipoEntidad": "Transaccion",
        "schemaVersion": 1,
        "version": 1,
        "creadoEn": "2026-12-03T10:00:00Z",
        "actualizadoEn": "2026-12-03T10:00:00Z",
        "id": ID,
        "fecha": "2026-12-03",
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "moneda": "EUR",
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["viaje"],
        "nota": "Cena",
        "origen": "MANUAL",
    }


def test_los_atributos_sin_valor_no_se_guardan(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    ingreso = datos(tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None, nota=None)
    repositorio.crear(USUARIO, Transaccion.registrar(ID, ingreso, INICIO))

    item = item_guardado(cliente_dynamodb)

    assert "naturalezaGasto" not in item
    assert "nota" not in item


# --- Upcasters: leer una versión antigua, editar y releer (ADR 0006, pendiente R4) ---------


def test_leer_v1_editar_y_releer_no_deja_un_item_hibrido(
    cliente_dynamodb: DynamoDBClient,
) -> None:
    # Cadena de prueba: en una hipotética v2, `formaDePago` pasó a llamarse `metodoPago`.
    def v1_a_v2(item: dict[str, Any]) -> dict[str, Any]:
        item["metodoPago"] = item.pop("formaDePago")
        return item

    cadena_v2 = CadenaDeUpcasters("Transaccion", version_actual=2, pasos={1: v1_a_v2})
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA, cadena=cadena_v2)

    # Un ítem v1 escrito por el código antiguo.
    RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA).crear(
        USUARIO, Transaccion.registrar(ID, datos(), INICIO)
    )
    antiguo = item_guardado(cliente_dynamodb)
    antiguo["formaDePago"] = antiguo.pop("metodoPago")
    guardar_en_crudo(cliente_dynamodb, antiguo)

    # El código nuevo lo lee (upcaster en memoria), lo edita y lo guarda.
    leida = repositorio.obtener(USUARIO, DIA, ID)
    assert leida is not None
    assert leida.datos.metodo_pago is MetodoPago.TARJETA
    assert item_guardado(cliente_dynamodb)["schemaVersion"] == 1  # leer no reescribe

    editada = leida.editar(datos(nota="editada"), INICIO + timedelta(minutes=1))
    repositorio.guardar_edicion(USUARIO, DIA, editada, 1)

    # Al releer: ítem v2 completo, sin restos del nombre antiguo.
    item = item_guardado(cliente_dynamodb)
    assert item["schemaVersion"] == 2
    assert item["metodoPago"] == "TARJETA"
    assert "formaDePago" not in item
    assert repositorio.obtener(USUARIO, DIA, ID) == editada


# --- Ítems corruptos ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "estropear",
    [
        lambda item: item.pop("schemaVersion"),
        lambda item: item.update(schemaVersion=99),  # escrito por un código más nuevo
        lambda item: item.update(categoria="CAPRICHOS"),
        lambda item: item.update(importeCentimos=0),
        lambda item: item.update(version="1"),
        lambda item: item.update(fecha="2026-12-04"),  # no coincide con la SK
        lambda item: item.pop("origen"),
    ],
)
def test_un_item_corrupto_es_un_error_de_datos(
    cliente_dynamodb: DynamoDBClient, estropear: Any
) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear(USUARIO, Transaccion.registrar(ID, datos(nota="secreta"), INICIO))
    item = item_guardado(cliente_dynamodb)
    estropear(item)
    guardar_en_crudo(cliente_dynamodb, item)

    with pytest.raises(ItemDeTransaccionCorrupto) as error:
        repositorio.obtener(USUARIO, DIA, ID)

    # El mensaje no lleva datos del ítem.
    assert "secreta" not in str(error.value)
    assert "1250" not in str(error.value)


# --- Paginación -------------------------------------------------------------------------------


def test_listar_recorre_todas_las_paginas(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA, tamano_pagina=2)
    ids = [f"0000000{n}-0000-4000-8000-000000000000" for n in range(5)]
    for id_ in ids:
        repositorio.crear(USUARIO, Transaccion.registrar(id_, datos(), INICIO))

    assert sorted(t.id for t in repositorio.listar_mes(USUARIO, Mes(2026, 12))) == ids
