"""El ejecutor de punta a punta en moto: API → ejecutor → stream → publicador → bus.

Los criterios de "terminado" de la etapa 7 con los handlers reales:
- invocar el ejecutor dos veces el mismo día crea una sola solicitud;
- cambiar `diaDelMes` después de generado el mes no crea otra;
- un recurrente con día 31 pide su transacción con fecha 30 de noviembre.

Las fechas son de 2025 (un "hoy" futuro se rechaza) y los recurrentes se crean por la API y
después se les retrocede `creadoEn` a 2020: si no, se habrían creado "después" del día que se
procesa y no contarían (revisión de seguridad de la etapa 7, R1).
"""

from collections.abc import Callable, Iterator
from typing import Any

import pytest
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_events.client import EventBridgeClient

from contextos.recurrentes.entrada.ejecutor import InvocacionNoValida
from plataforma.publicador.entrada import handler as publicador
from tests.integracion.conftest import BUS, LeerPublicados, LeerStream
from tests.integracion.eventos_http import USUARIO
from tests.integracion.recurrentes.conftest import ContextoFalso, Ejecutar, Llamar

Errores = Callable[[str, Any], list[str]]
ID = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"


@pytest.fixture
def publicar(
    cliente_eventos: EventBridgeClient, leer_stream: LeerStream, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Callable[[], dict[str, Any]]]:
    """Pasa por el publicador real lo nuevo del stream, como el mapeo de eventos de Lambda."""
    monkeypatch.setenv("BUS_EVENTOS", BUS)
    publicador._caso_de_uso.cache_clear()
    yield lambda: publicador.handler(leer_stream(), ContextoFalso())
    publicador._caso_de_uso.cache_clear()


def crear(llamar: Llamar, dia: int, tabla: Table | None = None) -> None:
    """Por la API; con `tabla`, además le retrocede `creadoEn` a 2020."""
    cuerpo = {
        "id": ID,
        "nombre": "Alquiler",
        "tipo": "GASTO",
        "importeCentimos": 80000,
        "categoria": "VIVIENDA",
        "metodoPago": "TRANSFERENCIA",
        "naturalezaGasto": "FIJO",
        "diaDelMes": dia,
        "activo": True,
    }
    cabeceras = {"Idempotency-Key": "5f0c6b1e-2d3a-4b5c-8d9e-0f1a2b3c4d5e"}
    assert llamar("POST", "/v1/recurrentes", cuerpo=cuerpo, cabeceras=cabeceras).status == 201
    if tabla is not None:
        tabla.update_item(
            Key={"PK": f"USER#{USUARIO}", "SK": f"REC#{ID}"},
            UpdateExpression="SET creadoEn = :antes",
            ExpressionAttributeValues={":antes": "2020-01-01T00:00:00Z"},
        )


def solicitudes(leer_publicados: LeerPublicados) -> list[dict[str, Any]]:
    return [e for e in leer_publicados() if e["detail-type"] == "TransaccionSolicitada"]


def test_dos_veces_el_mismo_dia_pide_una_sola_transaccion(
    llamar: Llamar,
    ejecutar: Ejecutar,
    publicar: Callable[[], dict[str, Any]],
    leer_publicados: LeerPublicados,
    errores_de_evento: Errores,
    tabla_datos: Table,
) -> None:
    crear(llamar, 15, tabla_datos)

    primera = ejecutar({"hoy": "2025-12-15"})
    segunda = ejecutar({"hoy": "2025-12-15"})

    assert (primera["generados"], segunda["generados"]) == (1, 0)
    assert publicar() == {"batchItemFailures": []}
    pedidas = solicitudes(leer_publicados)
    assert len(pedidas) == 1
    evento = pedidas[0]
    assert errores_de_evento("TransaccionSolicitada.v1", evento) == []
    assert evento["source"] == "finanzas.recurrentes"
    assert evento["detail"]["usuarioId"] == USUARIO
    assert evento["detail"]["correlationId"] == "recurrentes-invocacion-1"
    assert evento["detail"]["solicitud"]["id"] == f"REC-{ID}-2025-12"
    assert evento["detail"]["solicitud"]["fecha"] == "2025-12-15"
    assert evento["detail"]["solicitud"]["nota"] == "Alquiler"


def test_cambiar_el_dia_despues_de_generado_no_pide_otra(
    llamar: Llamar,
    ejecutar: Ejecutar,
    publicar: Callable[[], dict[str, Any]],
    leer_publicados: LeerPublicados,
    tabla_datos: Table,
) -> None:
    crear(llamar, 5, tabla_datos)
    ejecutar({"hoy": "2025-12-05"})
    etag = llamar("GET", f"/v1/recurrentes/{ID}").cabeceras["etag"]
    assert etag == '"2"'  # la marca subió la versión
    cuerpo = llamar("GET", f"/v1/recurrentes/{ID}").cuerpo
    cambio = {
        k: v
        for k, v in cuerpo.items()
        if k
        in {
            "nombre",
            "tipo",
            "importeCentimos",
            "categoria",
            "metodoPago",
            "naturalezaGasto",
            "activo",
        }
    } | {"diaDelMes": 20}
    assert (
        llamar("PUT", f"/v1/recurrentes/{ID}", cuerpo=cambio, cabeceras={"If-Match": etag}).status
        == 200
    )

    assert ejecutar({"hoy": "2025-12-20"})["generados"] == 0
    publicar()

    assert [e["detail"]["solicitud"]["fecha"] for e in solicitudes(leer_publicados)] == [
        "2025-12-05"
    ]


def test_el_31_pide_su_transaccion_el_30_de_noviembre(
    llamar: Llamar,
    ejecutar: Ejecutar,
    publicar: Callable[[], dict[str, Any]],
    leer_publicados: LeerPublicados,
    tabla_datos: Table,
) -> None:
    crear(llamar, 31, tabla_datos)

    assert ejecutar({"hoy": "2025-11-30"})["generados"] == 1
    publicar()

    solicitud = solicitudes(leer_publicados)[0]["detail"]["solicitud"]
    assert (solicitud["id"], solicitud["fecha"]) == (f"REC-{ID}-2025-11", "2025-11-30")


def test_sin_campos_usa_la_fecha_peninsular(ejecutar: Ejecutar) -> None:
    """Como lo invoca el Scheduler: sin `hoy`, la fecha de ahora (sin recurrentes, 0 y 0)."""
    resultado = ejecutar({})

    assert (resultado["candidatos"], resultado["generados"]) == (0, 0)
    assert len(resultado["hoy"]) == 10


def test_desde_el_scheduler_usa_la_hora_programada(
    llamar: Llamar,
    ejecutar: Ejecutar,
    publicar: Callable[[], dict[str, Any]],
    leer_publicados: LeerPublicados,
    tabla_datos: Table,
) -> None:
    """Programado el 15/12 a las 06:00 de Madrid (05:00 UTC): aunque el reintento llegue al
    día siguiente, se procesa el 15. Y el 31/03 a las 06:00 de Madrid son las 04:00 UTC."""
    crear(llamar, 15, tabla_datos)

    assert ejecutar({"programadoPara": "2025-12-15T05:00:00Z"})["hoy"] == "2025-12-15"
    assert ejecutar({"programadoPara": "2025-03-31T04:00:00Z"})["hoy"] == "2025-03-31"
    assert ejecutar({"programadoPara": "2025-12-14T23:30:00Z"})["hoy"] == "2025-12-15"
    publicar()

    assert len(solicitudes(leer_publicados)) == 1


@pytest.mark.parametrize(
    "evento",
    [
        {"hoy": "15/12/2026"},
        {"hoy": 20261215},
        {"hoy": "2025-12-15", "otro": 1},
        {"programadoPara": "2025-12-15T05:00:00"},  # sin zona
        {"programadoPara": "ayer"},
        {"hoy": "2999-01-01"},  # futuro: dejaría marcado un mes que no ha llegado
        {"otro": "2025-12-15"},
        ["2025-12-15"],
    ],
)
def test_una_invocacion_manual_mal_formada_falla(ejecutar: Ejecutar, evento: Any) -> None:
    with pytest.raises(InvocacionNoValida):
        ejecutar(evento)


def test_uno_creado_despues_del_dia_que_se_recupera_no_se_genera(
    llamar: Llamar, ejecutar: Ejecutar
) -> None:
    """Recuperar a mano un día pasado no genera un recurrente creado después (hoy)."""
    crear(llamar, 30)

    assert ejecutar({"hoy": "2025-11-30"}) == {"hoy": "2025-11-30", "candidatos": 1, "generados": 0}
