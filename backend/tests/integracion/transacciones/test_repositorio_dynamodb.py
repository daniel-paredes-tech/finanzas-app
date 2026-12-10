"""Lo propio del adaptador de DynamoDB: formato del ítem, upcasters, ítems corruptos y
paginación. El comportamiento del puerto está en test_repositorio_comportamiento.py."""

import traceback
from datetime import date, timedelta
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer
from botocore.exceptions import ClientError
from botocore.stub import Stubber
from mypy_boto3_dynamodb.client import DynamoDBClient

from compartido.mes import Mes
from compartido.upcasters import CadenaDeUpcasters
from contextos.transacciones.dominio.errores import TransaccionYaExiste, VersionDistinta
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.origen import Origen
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
        lambda item: item.update(nota=7),  # no es texto: antes daba un AttributeError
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


def test_el_error_de_un_item_corrupto_no_arrastra_el_valor_original(
    cliente_dynamodb: DynamoDBClient,
) -> None:
    # logger.exception imprime toda la cadena de excepciones (__cause__ y __context__): la
    # original ("Invalid isoformat string: '...'") llevaría el valor al log (seguridad, R4).
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear(USUARIO, Transaccion.registrar(ID, datos(), INICIO))
    item = item_guardado(cliente_dynamodb)
    item["fecha"] = "dato-secreto-123"
    guardar_en_crudo(cliente_dynamodb, item)

    with pytest.raises(ItemDeTransaccionCorrupto) as error:
        repositorio.obtener(USUARIO, DIA, ID)

    traza = "".join(traceback.format_exception(error.value))
    assert "dato-secreto-123" not in traza
    assert "ValueError" in str(error.value)  # el tipo sí, para poder investigar


# --- Conflictos con otras escrituras en curso ------------------------------------------------


def stub_con_error(cliente: DynamoDBClient, operacion: str, codigo: str, **campos: Any) -> Stubber:
    stub = Stubber(cliente)
    stub.add_client_error(
        operacion, service_error_code=codigo, http_status_code=400, modeled_fields=campos
    )
    stub.activate()
    return stub


def test_mover_con_otra_transaccion_en_curso_es_version_distinta(
    cliente_dynamodb: DynamoDBClient,
) -> None:
    # DynamoDB cancela la transacción con TransactionConflict si otra escritura toca el ítem
    # a la vez. Antes acababa en 500; es "alguien ha cambiado el ítem": 412.
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    original = Transaccion.registrar(ID, datos(), INICIO)
    movida = original.editar(datos(fecha="2026-11-28"), INICIO + timedelta(minutes=1))
    motivos = [{"Code": "TransactionConflict"}, {"Code": "None"}]

    with (
        stub_con_error(
            cliente_dynamodb,
            "transact_write_items",
            "TransactionCanceledException",
            CancellationReasons=motivos,
        ),
        pytest.raises(VersionDistinta),
    ):
        repositorio.guardar_edicion(USUARIO, DIA, movida, 1)


def _desde_ticket() -> Transaccion:
    return Transaccion.registrar(ID, datos(), INICIO, origen=Origen.TICKET, origen_id=ID)


@pytest.mark.parametrize(
    "motivo", ["ThrottlingError", "ValidationError", "ProvisionedThroughputExceeded"]
)
def test_un_ticket_cancelado_por_otro_motivo_no_es_ya_existe(
    cliente_dynamodb: DynamoDBClient, motivo: str
) -> None:
    # Segunda revisión de arquitectura de la etapa 8: un 409 haría creer al formulario que se ha
    # guardado (y gastaría la clave). Una cancelación que no es por la condición se propaga (5xx).
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)

    with (
        stub_con_error(
            cliente_dynamodb,
            "transact_write_items",
            "TransactionCanceledException",
            CancellationReasons=[{"Code": motivo}, {"Code": "None"}],
        ),
        pytest.raises(ClientError),
    ):
        repositorio.crear(USUARIO, _desde_ticket())


def test_un_ticket_con_otra_escritura_en_curso_es_ya_existe(
    cliente_dynamodb: DynamoDBClient,
) -> None:
    # Como en el PutItem de las demás: otra petición está creando ese mismo id a la vez.
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)

    with (
        stub_con_error(
            cliente_dynamodb,
            "transact_write_items",
            "TransactionCanceledException",
            CancellationReasons=[{"Code": "TransactionConflict"}, {"Code": "None"}],
        ),
        pytest.raises(TransaccionYaExiste),
    ):
        repositorio.crear(USUARIO, _desde_ticket())


def test_un_ticket_deja_su_guarda_y_una_plantilla_no(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    plantilla = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
    otro = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
    repositorio.crear(USUARIO, _desde_ticket())
    repositorio.crear(
        USUARIO,
        Transaccion.registrar(otro, datos(), INICIO, origen=Origen.PLANTILLA, origen_id=plantilla),
    )

    def guarda(id_: str) -> object:
        clave = {"PK": {"S": f"USER#{USUARIO}"}, "SK": {"S": f"TXID#{id_}"}}
        return cliente_dynamodb.get_item(TableName=TABLA, Key=clave).get("Item")

    assert guarda(ID) is not None
    assert guarda(otro) is None


@pytest.mark.parametrize("operacion", ["put_item", "delete_item"])
def test_escribir_con_otra_transaccion_en_curso_es_version_distinta(
    cliente_dynamodb: DynamoDBClient, operacion: str
) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    original = Transaccion.registrar(ID, datos(), INICIO)
    cambiada = original.editar(datos(nota="x"), INICIO + timedelta(minutes=1))

    with (
        stub_con_error(cliente_dynamodb, operacion, "TransactionConflictException"),
        pytest.raises(VersionDistinta),
    ):
        if operacion == "put_item":
            repositorio.guardar_edicion(USUARIO, DIA, cambiada, 1)
        else:
            repositorio.eliminar(USUARIO, DIA, ID, 1)


# --- Paginación -------------------------------------------------------------------------------


def test_listar_recorre_todas_las_paginas(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA, tamano_pagina=2)
    ids = [f"0000000{n}-0000-4000-8000-000000000000" for n in range(5)]
    for id_ in ids:
        repositorio.crear(USUARIO, Transaccion.registrar(id_, datos(), INICIO))

    assert sorted(t.id for t in repositorio.listar_mes(USUARIO, Mes(2026, 12), limite=100)) == ids


def test_listar_con_limite_para_en_cuanto_lo_alcanza(cliente_dynamodb: DynamoDBClient) -> None:
    # Mismo día: el orden de la SK es el del id. Lee hacia atrás (ScanIndexForward=False) y
    # no pide más páginas de las necesarias.
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA, tamano_pagina=2)
    ids = [f"0000000{n}-0000-4000-8000-000000000000" for n in range(5)]
    for id_ in ids:
        repositorio.crear(USUARIO, Transaccion.registrar(id_, datos(), INICIO))

    consultas: list[dict[str, Any]] = []
    original = cliente_dynamodb.query

    def query(**parametros: Any) -> Any:
        consultas.append(parametros)
        return original(**parametros)

    cliente_dynamodb.query = query  # type: ignore[method-assign]
    try:
        resultado = repositorio.listar_mes(USUARIO, Mes(2026, 12), limite=3)
    finally:
        cliente_dynamodb.query = original  # type: ignore[method-assign]

    assert sorted(t.id for t in resultado) == ids[2:]
    assert all(c["ScanIndexForward"] is False for c in consultas)
    assert [c["Limit"] for c in consultas] == [2, 1]


# --- origenId en el ítem -------------------------------------------------------------------


def test_origen_id_solo_se_guarda_si_tiene_valor(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    plantilla = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
    otro = "1a2b3c4d-0000-4000-8000-000000000009"
    repositorio.crear(USUARIO, Transaccion.registrar(ID, datos(), INICIO))
    repositorio.crear(
        USUARIO,
        Transaccion.registrar(otro, datos(), INICIO, origen=Origen.PLANTILLA, origen_id=plantilla),
    )

    def item(id_: str) -> dict[str, Any]:
        clave = {"PK": {"S": f"USER#{USUARIO}"}, "SK": {"S": f"TX#2026-12-03#{id_}"}}
        return cliente_dynamodb.get_item(TableName=TABLA, Key=clave)["Item"]

    assert "origenId" not in item(ID)
    assert item(otro)["origenId"] == {"S": plantilla}
    assert item(otro)["schemaVersion"] == {"N": "1"}  # atributo opcional nuevo: sin upcaster


# --- correlationId (ADR 0015) ------------------------------------------------------------


def test_guarda_el_correlation_id_de_la_peticion_en_curso(
    cliente_dynamodb: DynamoDBClient,
) -> None:
    peticiones = iter(["peticion-1", "peticion-2"])
    repositorio = RepositorioDeTransaccionesDynamoDB(
        cliente_dynamodb, TABLA, correlacion=lambda: next(peticiones)
    )
    original = Transaccion.registrar(ID, datos(), INICIO)
    repositorio.crear(USUARIO, original)
    assert item_guardado(cliente_dynamodb)["correlationId"] == "peticion-1"

    editada = original.editar(datos(nota="otra"), INICIO + timedelta(minutes=1))
    repositorio.guardar_edicion(USUARIO, DIA, editada, 1)
    assert item_guardado(cliente_dynamodb)["correlationId"] == "peticion-2"


def test_sin_correlation_id_no_se_guarda_el_atributo(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    repositorio.crear(USUARIO, Transaccion.registrar(ID, datos(), INICIO))

    assert "correlationId" not in item_guardado(cliente_dynamodb)


def test_el_correlation_id_no_llega_a_la_entidad(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeTransaccionesDynamoDB(
        cliente_dynamodb, TABLA, correlacion=lambda: "peticion-1"
    )
    transaccion = Transaccion.registrar(ID, datos(), INICIO)
    repositorio.crear(USUARIO, transaccion)

    assert repositorio.obtener(USUARIO, DIA, ID) == transaccion
