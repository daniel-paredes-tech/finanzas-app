"""El repositorio de tickets, igual en memoria y en DynamoDB (moto), y lo propio del adaptador
real: formato del ítem, cupo, upcasters, ítems corruptos y paginación."""

from datetime import date, timedelta
from typing import Any

import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table

from contextos.tickets.dominio.errores import TicketNoEncontrado, TicketYaExiste, VersionDistinta
from contextos.tickets.dominio.ticket import Ticket
from contextos.tickets.infraestructura.item_ticket import ItemDeTicketCorrupto
from contextos.tickets.infraestructura.repositorio_dynamodb import RepositorioDeTicketsDynamoDB
from tests.unit.tickets.dobles import TicketsEnMemoria
from tests.unit.tickets.fabricas import (
    ID,
    INICIO,
    OTRO_ID,
    OTRO_USUARIO,
    USUARIO,
    datos_leidos,
    id_numero,
)

TABLA = "finanzas-datos-test"
DIA = date(2026, 12, 10)
DESPUES = INICIO + timedelta(seconds=5)


@pytest.fixture(params=["memoria", "dynamodb"])
def repo(request: pytest.FixtureRequest) -> Any:
    if request.param == "memoria":
        return TicketsEnMemoria()
    return RepositorioDeTicketsDynamoDB(request.getfixturevalue("cliente_dynamodb"), TABLA)


# --- Comportamiento común (doble y adaptador) -------------------------------------------


def test_crear_con_cupo_y_obtener(repo: Any) -> None:
    ticket = Ticket.crear(ID, INICIO)

    assert repo.crear_con_cupo(USUARIO, ticket, DIA, 10) is True

    assert repo.obtener(USUARIO, ID) == ticket
    assert repo.obtener(OTRO_USUARIO, ID) is None


def test_el_cupo_no_pasa_del_limite(repo: Any) -> None:
    for n in range(3):
        assert repo.crear_con_cupo(USUARIO, Ticket.crear(id_numero(n), INICIO), DIA, 3)

    assert repo.crear_con_cupo(USUARIO, Ticket.crear(ID, INICIO), DIA, 3) is False
    assert repo.obtener(USUARIO, ID) is None
    # Otro día, otro cupo; otra persona, otro cupo.
    assert repo.crear_con_cupo(USUARIO, Ticket.crear(ID, INICIO), DIA + timedelta(days=1), 3)
    assert repo.crear_con_cupo(OTRO_USUARIO, Ticket.crear(OTRO_ID, INICIO), DIA, 3)


def test_un_id_repetido_no_gasta_cupo(repo: Any) -> None:
    repo.crear_con_cupo(USUARIO, Ticket.crear(ID, INICIO), DIA, 2)

    with pytest.raises(TicketYaExiste):
        repo.crear_con_cupo(USUARIO, Ticket.crear(ID, INICIO), DIA, 2)

    # Queda una foto del cupo: la segunda entra, la tercera no.
    assert repo.crear_con_cupo(USUARIO, Ticket.crear(OTRO_ID, INICIO), DIA, 2) is True
    assert repo.crear_con_cupo(USUARIO, Ticket.crear(id_numero(9), INICIO), DIA, 2) is False


def test_guardar_una_transicion_con_la_version_esperada(repo: Any) -> None:
    ticket = Ticket.crear(ID, INICIO)
    repo.crear_con_cupo(USUARIO, ticket, DIA, 10)
    leido = ticket.leido(datos_leidos(), DESPUES)

    repo.guardar(USUARIO, leido, 1)

    assert repo.obtener(USUARIO, ID) == leido


def test_guardar_otra_vez_lo_mismo_no_es_un_conflicto(repo: Any) -> None:
    ticket = Ticket.crear(ID, INICIO)
    repo.crear_con_cupo(USUARIO, ticket, DIA, 10)
    leido = ticket.leido(datos_leidos(), DESPUES)
    repo.guardar(USUARIO, leido, 1)

    repo.guardar(USUARIO, leido, 1)  # un reintento de boto3

    assert repo.obtener(USUARIO, ID) == leido


def test_guardar_con_otra_version_o_sin_ticket(repo: Any) -> None:
    ticket = Ticket.crear(ID, INICIO)
    repo.crear_con_cupo(USUARIO, ticket, DIA, 10)
    repo.guardar(USUARIO, ticket.fallido(DESPUES), 1)

    with pytest.raises(VersionDistinta):
        repo.guardar(USUARIO, ticket.leido(datos_leidos(), DESPUES), 1)
    with pytest.raises(TicketNoEncontrado):
        repo.guardar(OTRO_USUARIO, ticket.fallido(DESPUES), 1)


def test_eliminar(repo: Any) -> None:
    repo.crear_con_cupo(USUARIO, Ticket.crear(ID, INICIO), DIA, 10)

    with pytest.raises(VersionDistinta):
        repo.eliminar(USUARIO, ID, 2)
    with pytest.raises(TicketNoEncontrado):
        repo.eliminar(OTRO_USUARIO, ID, 1)
    repo.eliminar(USUARIO, ID, 1)

    assert repo.obtener(USUARIO, ID) is None
    with pytest.raises(TicketNoEncontrado):
        repo.eliminar(USUARIO, ID, 1)


def test_listar_solo_los_de_la_persona_y_sin_el_cupo(repo: Any) -> None:
    for n in range(3):
        repo.crear_con_cupo(USUARIO, Ticket.crear(id_numero(n), INICIO), DIA, 10)
    repo.crear_con_cupo(OTRO_USUARIO, Ticket.crear(ID, INICIO), DIA, 10)

    tickets = repo.listar(USUARIO, limite=10)

    assert sorted(t.id for t in tickets) == [id_numero(n) for n in range(3)]
    assert len(repo.listar(USUARIO, limite=2)) == 2


# --- Solo el adaptador real --------------------------------------------------------------


@pytest.fixture
def dynamo(cliente_dynamodb: DynamoDBClient) -> RepositorioDeTicketsDynamoDB:
    return RepositorioDeTicketsDynamoDB(cliente_dynamodb, TABLA, tamano_pagina=2)


def test_formato_del_item_y_del_cupo(
    dynamo: RepositorioDeTicketsDynamoDB, tabla_datos: Table
) -> None:
    ticket = Ticket.crear(ID, INICIO)
    dynamo.crear_con_cupo(USUARIO, ticket, DIA, 10)
    dynamo.guardar(USUARIO, ticket.leido(datos_leidos(comercio=None), DESPUES), 1)

    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": f"RECEIPT#{ID}"})["Item"]
    assert item == {
        "PK": f"USER#{USUARIO}",
        "SK": f"RECEIPT#{ID}",
        "tipoEntidad": "Ticket",
        "schemaVersion": 1,
        "version": 2,
        "creadoEn": "2026-12-10T09:00:00Z",
        "actualizadoEn": "2026-12-10T09:00:05Z",
        "expiraEn": int((INICIO + timedelta(days=30)).timestamp()),
        "id": ID,
        "estado": "PENDIENTE",
        # Lo que no se leyó no se guarda (aquí, el comercio).
        "datosExtraidos": {
            "fecha": "2026-12-05",
            "importeCentimos": 1579,
            "categoria": "ALIMENTACION",
            "metodoPago": "TARJETA",
        },
    }
    cupo = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": "RECEIPTQUOTA#2026-12-10"})
    assert cupo["Item"]["fotos"] == 1
    assert cupo["Item"]["tipoEntidad"] == "CupoDeFotos"
    assert cupo["Item"]["expiraEn"] == int(INICIO.replace(hour=0).timestamp()) + 2 * 86400


def test_la_lista_pagina(dynamo: RepositorioDeTicketsDynamoDB) -> None:
    for n in range(5):
        dynamo.crear_con_cupo(USUARIO, Ticket.crear(id_numero(n), INICIO), DIA, 10)

    assert len(dynamo.listar(USUARIO, limite=10)) == 5
    assert len(dynamo.listar(USUARIO, limite=3)) == 3


@pytest.mark.parametrize(
    "cambios",
    [
        {"schemaVersion": 2},  # de una versión futura del código
        {"estado": "DESCARTADO"},
        {"version": "1"},
        {"datosExtraidos": {"importeCentimos": 0}},
        {"estado": "PENDIENTE"},  # pendiente sin datos
    ],
)
def test_un_item_corrupto_se_detecta(
    dynamo: RepositorioDeTicketsDynamoDB, tabla_datos: Table, cambios: dict[str, Any]
) -> None:
    dynamo.crear_con_cupo(USUARIO, Ticket.crear(ID, INICIO), DIA, 10)
    item = tabla_datos.get_item(Key={"PK": f"USER#{USUARIO}", "SK": f"RECEIPT#{ID}"})["Item"]
    tabla_datos.put_item(Item=item | cambios)

    with pytest.raises(ItemDeTicketCorrupto) as error:
        dynamo.obtener(USUARIO, ID)
    assert "1579" not in str(error.value)
