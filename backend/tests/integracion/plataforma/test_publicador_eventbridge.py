"""El adaptador PublicadorEventBridge contra un bus de moto, y sus fallos parciales con Stubber."""

from typing import Any

import pytest
from botocore.stub import Stubber
from mypy_boto3_events.client import EventBridgeClient

from plataforma.publicador.aplicacion.evento_de_dominio import EventoDeDominio
from plataforma.publicador.infraestructura.publicador_eventbridge import PublicadorEventBridge
from tests.integracion.plataforma.conftest import BUS, LeerPublicados


def evento(n: int) -> EventoDeDominio:
    return EventoDeDominio(
        "finanzas.prueba", "AlgoPaso", {"version": 1, "n": n, "etiqueta": "café-ñandú"}
    )


def test_publica_en_el_bus(
    cliente_eventos: EventBridgeClient, leer_publicados: LeerPublicados
) -> None:
    publicador = PublicadorEventBridge(cliente_eventos, BUS)

    assert publicador.publicar([evento(1), evento(2)]) is None

    publicados = sorted(leer_publicados(), key=lambda e: e["detail"]["n"])
    assert [(e["source"], e["detail-type"]) for e in publicados] == [
        ("finanzas.prueba", "AlgoPaso"),
        ("finanzas.prueba", "AlgoPaso"),
    ]
    assert [e["detail"] for e in publicados] == [
        {"version": 1, "n": 1, "etiqueta": "café-ñandú"},
        {"version": 1, "n": 2, "etiqueta": "café-ñandú"},
    ]


def test_nada_que_publicar_no_llama_al_bus(cliente_eventos: EventBridgeClient) -> None:
    with Stubber(cliente_eventos):  # sin respuestas preparadas: cualquier llamada fallaría
        assert PublicadorEventBridge(cliente_eventos, BUS).publicar([]) is None


def test_mas_de_diez_es_un_error_de_programacion(cliente_eventos: EventBridgeClient) -> None:
    with pytest.raises(ValueError):
        PublicadorEventBridge(cliente_eventos, BUS).publicar([evento(n) for n in range(11)])


def _respuesta(entradas: list[dict[str, Any]]) -> dict[str, Any]:
    fallidas = sum("ErrorCode" in e for e in entradas)
    return {"FailedEntryCount": fallidas, "Entries": entradas}


@pytest.mark.parametrize(
    ("entradas", "esperado"),
    [
        pytest.param(
            [{"EventId": "1"}, {"ErrorCode": "ThrottlingException"}, {"EventId": "3"}],
            1,
            id="la-segunda-rechazada",
        ),
        pytest.param(
            [{"ErrorCode": "InternalFailure"}, {"ErrorCode": "InternalFailure"}, {}],
            0,
            id="las-dos-primeras",
        ),
    ],
)
def test_un_fallo_parcial_devuelve_la_primera_rechazada(
    cliente_eventos: EventBridgeClient, entradas: list[dict[str, Any]], esperado: int
) -> None:
    with Stubber(cliente_eventos) as stub:
        stub.add_response("put_events", _respuesta(entradas))

        resultado = PublicadorEventBridge(cliente_eventos, BUS).publicar(
            [evento(1), evento(2), evento(3)]
        )

    assert resultado == esperado


def test_fallidas_sin_marcar_se_reintentan_todas(cliente_eventos: EventBridgeClient) -> None:
    with Stubber(cliente_eventos) as stub:
        stub.add_response("put_events", {"FailedEntryCount": 1, "Entries": [{"EventId": "1"}]})

        assert PublicadorEventBridge(cliente_eventos, BUS).publicar([evento(1)]) == 0


def test_si_la_llamada_falla_lanza_la_excepcion(cliente_eventos: EventBridgeClient) -> None:
    with Stubber(cliente_eventos) as stub:
        stub.add_client_error("put_events", "AccessDeniedException")

        with pytest.raises(Exception, match="AccessDenied"):
            PublicadorEventBridge(cliente_eventos, BUS).publicar([evento(1)])
