"""Lo específico del adaptador DynamoDB de plantillas: formato del ítem, upcasters, ítems
corruptos, conflictos y paginación. El comportamiento común está en
test_repositorio_comportamiento.py."""

import traceback
from datetime import timedelta
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.stub import Stubber
from mypy_boto3_dynamodb.client import DynamoDBClient

from compartido.upcasters import CadenaDeUpcasters
from contextos.plantillas.dominio.errores import VersionDistinta
from contextos.plantillas.dominio.plantilla import Plantilla
from contextos.plantillas.infraestructura.item_plantilla import ItemDePlantillaCorrupto
from contextos.plantillas.infraestructura.repositorio_dynamodb import (
    RepositorioDePlantillasDynamoDB,
)
from tests.unit.plantillas.aplicacion.fabricas import ID, INICIO, USUARIO, datos, id_numero

TABLA = "finanzas-datos-test"
CLAVE = {"PK": {"S": f"USER#{USUARIO}"}, "SK": {"S": f"TEMPLATE#{ID}"}}


def item_guardado(cliente: DynamoDBClient) -> dict[str, Any]:
    respuesta = cliente.get_item(TableName=TABLA, Key=CLAVE, ConsistentRead=True)
    deserializador = TypeDeserializer()
    return {k: deserializador.deserialize(v) for k, v in respuesta["Item"].items()}


def guardar_en_crudo(cliente: DynamoDBClient, item: dict[str, Any]) -> None:
    serializador = TypeSerializer()
    cliente.put_item(TableName=TABLA, Item={k: serializador.serialize(v) for k, v in item.items()})


# --- Formato del ítem ------------------------------------------------------------------------


def test_formato_del_item(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear(USUARIO, Plantilla.crear(ID, datos(orden=2), INICIO))

    assert item_guardado(cliente_dynamodb) == {
        "PK": f"USER#{USUARIO}",
        "SK": f"TEMPLATE#{ID}",
        "tipoEntidad": "Plantilla",
        "schemaVersion": 1,
        "version": 1,
        "creadoEn": "2026-12-06T10:00:00Z",
        "actualizadoEn": "2026-12-06T10:00:00Z",
        "id": ID,
        "nombre": "Café",
        "tipo": "GASTO",
        "importeCentimos": 150,
        "moneda": "EUR",
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["desayuno"],
        "orden": 2,
    }


def test_los_atributos_sin_valor_no_se_guardan(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA)
    sin_nada = datos(
        tipo="INGRESO",
        categoria="NOMINA",
        naturaleza_gasto=None,
        importe_centimos=None,
        metodo_pago=None,
    )
    repositorio.crear(USUARIO, Plantilla.crear(ID, sin_nada, INICIO))

    item = item_guardado(cliente_dynamodb)
    for atributo in ("importeCentimos", "moneda", "metodoPago", "naturalezaGasto"):
        assert atributo not in item


def test_leer_v1_editar_y_releer_no_deja_un_item_hibrido(
    cliente_dynamodb: DynamoDBClient,
) -> None:
    # Cadena de prueba: en una hipotética v2, `posicion` pasó a llamarse `orden`.
    def v1_a_v2(item: dict[str, Any]) -> dict[str, Any]:
        item["orden"] = item.pop("posicion")
        return item

    cadena_v2 = CadenaDeUpcasters("Plantilla", version_actual=2, pasos={1: v1_a_v2})
    repositorio = RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA, cadena=cadena_v2)
    RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA).crear(
        USUARIO, Plantilla.crear(ID, datos(orden=3), INICIO)
    )
    antiguo = item_guardado(cliente_dynamodb)
    antiguo["posicion"] = antiguo.pop("orden")
    guardar_en_crudo(cliente_dynamodb, antiguo)

    leida = repositorio.obtener(USUARIO, ID)
    assert leida is not None
    assert leida.datos.orden == 3
    assert item_guardado(cliente_dynamodb)["schemaVersion"] == 1  # leer no reescribe

    cambiada = leida.editar(datos(orden=5), INICIO + timedelta(minutes=1))
    repositorio.guardar_edicion(USUARIO, cambiada, 1)

    item = item_guardado(cliente_dynamodb)
    assert (item["schemaVersion"], item["orden"]) == (2, 5)
    assert "posicion" not in item


# --- Ítems corruptos ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "estropear",
    [
        lambda item: item.pop("schemaVersion"),
        lambda item: item.update(schemaVersion=99),  # escrito por un código más nuevo
        lambda item: item.update(categoria="CAPRICHOS"),
        lambda item: item.update(importeCentimos=0),
        lambda item: item.update(version="1"),
        lambda item: item.update(id=id_numero(7)),  # no coincide con la SK
        lambda item: item.pop("nombre"),
        lambda item: item.update(nombre=7),
        lambda item: item.update(orden=5000),
        lambda item: item.pop("moneda"),  # importe sin moneda
    ],
)
def test_un_item_corrupto_es_un_error_de_datos(
    cliente_dynamodb: DynamoDBClient, estropear: Any
) -> None:
    repositorio = RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear(USUARIO, Plantilla.crear(ID, datos(nombre="Secreto"), INICIO))
    item = item_guardado(cliente_dynamodb)
    estropear(item)
    guardar_en_crudo(cliente_dynamodb, item)

    with pytest.raises(ItemDePlantillaCorrupto) as error:
        repositorio.obtener(USUARIO, ID)

    assert "Secreto" not in str(error.value)
    assert "150" not in str(error.value)


def test_el_error_de_un_item_corrupto_no_arrastra_el_valor_original(
    cliente_dynamodb: DynamoDBClient,
) -> None:
    repositorio = RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear(USUARIO, Plantilla.crear(ID, datos(), INICIO))
    item = item_guardado(cliente_dynamodb)
    item["creadoEn"] = "dato-secreto-123"
    guardar_en_crudo(cliente_dynamodb, item)

    with pytest.raises(ItemDePlantillaCorrupto) as error:
        repositorio.obtener(USUARIO, ID)

    traza = "".join(traceback.format_exception(error.value))
    assert "dato-secreto-123" not in traza
    assert "ValueError" in str(error.value)


# --- Conflictos con otras escrituras en curso ------------------------------------------------


@pytest.mark.parametrize("operacion", ["put_item", "delete_item"])
def test_escribir_con_otra_transaccion_en_curso_es_version_distinta(
    cliente_dynamodb: DynamoDBClient, operacion: str
) -> None:
    repositorio = RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA)
    original = Plantilla.crear(ID, datos(), INICIO)
    cambiada = original.editar(datos(orden=1), INICIO + timedelta(minutes=1))
    stub = Stubber(cliente_dynamodb)
    stub.add_client_error(
        operacion, service_error_code="TransactionConflictException", http_status_code=400
    )

    with stub, pytest.raises(VersionDistinta):
        if operacion == "put_item":
            repositorio.guardar_edicion(USUARIO, cambiada, 1)
        else:
            repositorio.eliminar(USUARIO, ID, 1)


# --- Paginación -------------------------------------------------------------------------------


def test_listar_recorre_las_paginas_y_para_en_el_limite(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA, tamano_pagina=2)
    ids = [id_numero(n) for n in range(5)]
    for id_ in ids:
        repositorio.crear(USUARIO, Plantilla.crear(id_, datos(), INICIO))

    assert sorted(p.id for p in repositorio.listar(USUARIO, limite=10)) == ids
    assert len(repositorio.listar(USUARIO, limite=3)) == 3


def test_solo_escribe_items_template(cliente_dynamodb: DynamoDBClient) -> None:
    # IAM no puede limitar el prefijo de la SK (LeadingKeys solo mira la PK): el rol de
    # plantillas podría escribir un TX#. Que solo toque TEMPLATE# (ADR 0005, docs/modelo-datos.md)
    # lo garantiza el código, y este test (revisión de seguridad de la etapa 4, R6).
    repositorio = RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA)
    original = Plantilla.crear(ID, datos(), INICIO)
    repositorio.crear(USUARIO, original)
    repositorio.guardar_edicion(
        USUARIO, original.editar(datos(orden=4), INICIO + timedelta(minutes=1)), 1
    )
    repositorio.crear(USUARIO, Plantilla.crear(id_numero(2), datos(), INICIO))
    repositorio.eliminar(USUARIO, id_numero(2), 1)

    claves = cliente_dynamodb.scan(TableName=TABLA, ProjectionExpression="SK")["Items"]
    assert [c["SK"]["S"] for c in claves] == [f"TEMPLATE#{ID}"]


def test_listar_no_ve_otros_prefijos_del_usuario(cliente_dynamodb: DynamoDBClient) -> None:
    # Misma PK que las transacciones: solo TEMPLATE# es de este contexto.
    guardar_en_crudo(cliente_dynamodb, {"PK": f"USER#{USUARIO}", "SK": f"TX#2026-12-03#{ID}"})
    repositorio = RepositorioDePlantillasDynamoDB(cliente_dynamodb, TABLA)

    assert repositorio.listar(USUARIO, limite=10) == []
