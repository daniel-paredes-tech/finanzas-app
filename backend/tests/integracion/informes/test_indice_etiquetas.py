"""Índice de etiquetas: la batería común (falso y DynamoDB), el formato del ítem y el handler
`finanzas-proyector-etiquetas` de punta a punta (ADR 0017, decisión 4)."""

import io
import logging
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_events.client import EventBridgeClient

from contextos.informes.aplicacion.repositorio_indice_etiquetas import (
    RepositorioDeIndiceDeEtiquetas,
)
from contextos.informes.dominio.movimiento import TipoMovimiento
from contextos.informes.entrada import proyector_etiquetas
from contextos.informes.infraestructura.repositorio_indice_etiquetas_dynamodb import (
    RepositorioDeIndiceDeEtiquetasDynamoDB,
)
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.repositorio_dynamodb import (
    RepositorioDeTransaccionesDynamoDB,
)
from plataforma.publicador.entrada.dependencias import publicar_cambios_con_cliente
from plataforma.publicador.entrada.registros_stream import a_cambios_hasta_el_primer_ilegible
from tests.integracion.conftest import BUS, LeerPublicados, LeerStream
from tests.unit.informes.falsos import AHORA, OTRO_USUARIO, USUARIO, IndiceEnMemoria, movimiento
from tests.unit.transacciones.aplicacion.fabricas import ID, INICIO, datos

TABLA = "finanzas-datos-test"
EXPIRA = AHORA + timedelta(days=30)


@pytest.fixture(params=["memoria", "dynamodb"])
def indice(request: pytest.FixtureRequest) -> RepositorioDeIndiceDeEtiquetas:
    if request.param == "memoria":
        return IndiceEnMemoria()
    cliente: DynamoDBClient = request.getfixturevalue("cliente_dynamodb")
    return RepositorioDeIndiceDeEtiquetasDynamoDB(cliente, TABLA)


# --- Batería común -------------------------------------------------------------------------


def test_indexar_y_leer_por_fecha(indice: RepositorioDeIndiceDeEtiquetas) -> None:
    indice.indexar(USUARIO, "viaje", movimiento("b", fecha=date(2026, 12, 9)), AHORA)
    indice.indexar(USUARIO, "viaje", movimiento("a", fecha=date(2026, 11, 2)), AHORA)
    indice.indexar(USUARIO, "otra", movimiento("c"), AHORA)
    indice.indexar(OTRO_USUARIO, "viaje", movimiento("d"), AHORA)

    entradas = indice.con_etiqueta(USUARIO, "viaje")

    assert [(e.fecha, e.id) for e in entradas] == [
        (date(2026, 11, 2), "a"),
        (date(2026, 12, 9), "b"),
    ]
    assert entradas[0].tipo is TipoMovimiento.GASTO
    assert entradas[0].importe_centimos == 1250


def test_una_etiqueta_no_ve_las_que_empiezan_igual(indice: RepositorioDeIndiceDeEtiquetas) -> None:
    indice.indexar(USUARIO, "viaje-lisboa", movimiento("a"), AHORA)

    assert indice.con_etiqueta(USUARIO, "viaje") == []


def test_version_mas_nueva_gana_y_atrasada_no(indice: RepositorioDeIndiceDeEtiquetas) -> None:
    indice.indexar(USUARIO, "viaje", movimiento(version=2, importe_centimos=999), AHORA)
    indice.indexar(USUARIO, "viaje", movimiento(version=1, importe_centimos=1), AHORA)
    assert [e.importe_centimos for e in indice.con_etiqueta(USUARIO, "viaje")] == [999]

    indice.indexar(USUARIO, "viaje", movimiento(version=3, importe_centimos=5), AHORA)
    assert [e.importe_centimos for e in indice.con_etiqueta(USUARIO, "viaje")] == [5]


def test_la_lapida_gana_a_su_version_y_no_a_una_mas_nueva(
    indice: RepositorioDeIndiceDeEtiquetas,
) -> None:
    indice.desindexar(USUARIO, "viaje", movimiento(), 2, AHORA, EXPIRA)
    indice.indexar(USUARIO, "viaje", movimiento(version=2), AHORA)
    assert indice.con_etiqueta(USUARIO, "viaje") == []

    indice.indexar(USUARIO, "viaje", movimiento(version=3), AHORA)
    indice.desindexar(USUARIO, "viaje", movimiento(), 2, AHORA, EXPIRA)
    assert [e.version for e in indice.con_etiqueta(USUARIO, "viaje")] == [3]


# --- Formato -------------------------------------------------------------------------------


def todos(cliente: DynamoDBClient) -> list[dict[str, Any]]:
    deserializador = TypeDeserializer()
    return [
        {k: deserializador.deserialize(v) for k, v in item.items()}
        for item in cliente.scan(TableName=TABLA)["Items"]
    ]


def test_formato_de_la_entrada_y_de_la_lapida(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeIndiceDeEtiquetasDynamoDB(cliente_dynamodb, TABLA)
    repositorio.indexar(USUARIO, "café", movimiento(), AHORA)

    assert todos(cliente_dynamodb) == [
        {
            "PK": f"USER#{USUARIO}",
            "SK": "TAG#café#2026-12-03#tx-1",
            "tipoEntidad": "IndiceEtiqueta",
            "schemaVersion": 1,
            "creadoEn": "2026-12-03T10:00:00Z",
            "actualizadoEn": "2026-12-03T10:00:00Z",
            "versionTx": 1,
            "tipo": "GASTO",
            "importeCentimos": 1250,
        }
    ]

    repositorio.desindexar(USUARIO, "café", movimiento(), 2, AHORA, EXPIRA)

    (lapida,) = todos(cliente_dynamodb)
    assert (lapida["eliminada"], lapida["versionTx"]) == (True, 2)
    assert "importeCentimos" not in lapida and "tipo" not in lapida


def test_solo_escribe_items_tag(cliente_dynamodb: DynamoDBClient) -> None:
    repositorio = RepositorioDeIndiceDeEtiquetasDynamoDB(cliente_dynamodb, TABLA)
    repositorio.indexar(USUARIO, "viaje", movimiento("a"), AHORA)
    repositorio.desindexar(USUARIO, "viaje", movimiento("b"), 1, AHORA, EXPIRA)

    assert {item["SK"].split("#")[0] for item in todos(cliente_dynamodb)} == {"TAG"}


def test_una_etiqueta_con_almohadilla_no_llega_a_la_clave(
    cliente_dynamodb: DynamoDBClient,
) -> None:
    with pytest.raises(ValueError):
        RepositorioDeIndiceDeEtiquetasDynamoDB(cliente_dynamodb, TABLA).indexar(
            USUARIO, "a#b", movimiento(), AHORA
        )
    assert todos(cliente_dynamodb) == []


# --- Handler de punta a punta --------------------------------------------------------------


@dataclass
class ContextoFalso:
    function_name: str = "finanzas-proyector-etiquetas"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-proyector-etiquetas"
    )
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000


@pytest.fixture
def publicar(
    leer_stream: LeerStream,
    leer_publicados: LeerPublicados,
    cliente_eventos: EventBridgeClient,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Any]:
    """Publica lo nuevo del stream con el publicador real y devuelve lo que llega al bus."""
    monkeypatch.setenv("TABLA_DATOS", TABLA)
    proyector_etiquetas._caso_de_uso.cache_clear()

    def hacer() -> list[dict[str, Any]]:
        cambios, ilegible = a_cambios_hasta_el_primer_ilegible(leer_stream()["Records"])
        assert ilegible is None
        resultado = publicar_cambios_con_cliente(cliente_eventos, BUS).ejecutar(cambios)
        assert resultado.fallo is None
        return leer_publicados()

    yield hacer
    proyector_etiquetas._caso_de_uso.cache_clear()


def test_alta_edicion_y_baja_mantienen_el_indice(
    publicar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    transacciones = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    indice = RepositorioDeIndiceDeEtiquetasDynamoDB(cliente_dynamodb, TABLA)
    original = Transaccion.registrar(ID, datos(etiquetas=["viaje", "lisboa"]), INICIO)
    transacciones.crear(USUARIO, original)
    editada = original.editar(datos(etiquetas=["viaje"]), INICIO + timedelta(minutes=1))
    transacciones.guardar_edicion(USUARIO, date(2026, 12, 3), editada, 1)

    eventos = publicar()
    for evento in reversed(eventos):  # desordenados a propósito
        proyector_etiquetas.handler(evento, ContextoFalso())

    assert [e.version for e in indice.con_etiqueta(USUARIO, "viaje")] == [2]
    assert indice.con_etiqueta(USUARIO, "lisboa") == []

    transacciones.eliminar(USUARIO, date(2026, 12, 3), ID, 2)
    for evento in publicar():
        proyector_etiquetas.handler(evento, ContextoFalso())

    assert indice.con_etiqueta(USUARIO, "viaje") == []


def test_los_items_del_indice_no_publican_eventos(
    publicar: Any, cliente_dynamodb: DynamoDBClient
) -> None:
    """En AWS no llegan al publicador (filtro del mapeo, ADR 0015); aquí se comprueba que, si
    llegaran, tampoco saldría ningún evento."""
    RepositorioDeIndiceDeEtiquetasDynamoDB(cliente_dynamodb, TABLA).indexar(
        USUARIO, "viaje", movimiento(), AHORA
    )

    assert publicar() == []


@pytest.fixture
def logs() -> Iterator[io.StringIO]:
    salida = io.StringIO()
    manejador = logging.StreamHandler(salida)
    manejador.setFormatter(proyector_etiquetas.logger.registered_formatter)
    proyector_etiquetas.logger.addHandler(manejador)
    yield salida
    logging.getLogger(proyector_etiquetas.logger.name).removeHandler(manejador)


def test_los_logs_no_llevan_etiquetas_ni_importes(
    publicar: Any, cliente_dynamodb: DynamoDBClient, logs: io.StringIO
) -> None:
    transacciones = RepositorioDeTransaccionesDynamoDB(cliente_dynamodb, TABLA)
    transacciones.crear(
        USUARIO,
        Transaccion.registrar(
            ID, datos(importe_centimos=987654, etiquetas=["cumple-de-ana"]), INICIO
        ),
    )

    for evento in publicar():
        proyector_etiquetas.handler(evento, ContextoFalso())

    salida = logs.getvalue()
    assert "Evento indexado" in salida
    for dato in ("987654", "cumple-de-ana", USUARIO):
        assert dato not in salida
