"""Esquemas de la API de tickets (ADR 0024 y 0025), con ejemplos válidos e inválidos."""

from collections.abc import Callable
from typing import Any

import pytest

Errores = Callable[[str, Any], list[str]]
ID = "7d4e3f2a-1b0c-4d9e-8f7a-6b5c4d3e2f1a"


def datos_extraidos(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "fecha": "2026-12-05",
        "importeCentimos": 1579,
        "categoria": "ALIMENTACION",
        "metodoPago": "TARJETA",
        "comercio": "Supermercado Ejemplo",
    }
    return base | cambios


def ticket(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": ID,
        "estado": "PENDIENTE",
        "creadoEn": "2026-12-10T09:00:00Z",
        "version": 2,
        "datosExtraidos": datos_extraidos(),
    }
    return base | cambios


def url_de_subida(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": ID,
        "url": "https://finanzas-tickets-x.s3.eu-south-2.amazonaws.com/",
        "campos": {"key": f"fotos/x/{ID}.jpg", "Content-Type": "image/jpeg"},
        "caducaEn": "2026-12-10T09:05:00Z",
        "tamanoMaximoBytes": 2097152,
    }
    return base | cambios


# --- Entrada ---------------------------------------------------------------------------


def test_un_ticket_nuevo_solo_lleva_su_id(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("TicketNuevo", {"id": ID}) == []
    assert errores_de_esquema("TicketNuevo", {})
    assert errores_de_esquema("TicketNuevo", {"id": "123"})
    assert errores_de_esquema("TicketNuevo", {"id": ID, "s3Key": "otra/ruta.jpg"})


# --- Respuestas ------------------------------------------------------------------------


def test_la_url_de_subida(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("UrlDeSubidaDeTicket", url_de_subida()) == []
    assert errores_de_esquema("UrlDeSubidaDeTicket", url_de_subida(url="http://x/"))
    assert errores_de_esquema("UrlDeSubidaDeTicket", url_de_subida(tamanoMaximoBytes=10**7))


@pytest.mark.parametrize(
    "valido",
    [
        ticket(),
        ticket(estado="CONFIRMADO", version=3),
        ticket(estado="PROCESANDO", version=1, datosExtraidos=None),
        ticket(estado="FALLIDO", datosExtraidos=None),
        ticket(datosExtraidos={}),  # nada legible: la persona lo rellena todo
        ticket(datosExtraidos={"importeCentimos": 1579}),
    ],
)
def test_acepta_tickets_validos(errores_de_esquema: Errores, valido: dict[str, Any]) -> None:
    assert errores_de_esquema("Ticket", valido) == []


@pytest.mark.parametrize(
    ("caso", "datos"),
    [
        ("estado desconocido", ticket(estado="DESCARTADO")),
        ("sin datosExtraidos", {k: v for k, v in ticket().items() if k != "datosExtraidos"}),
        ("versión 0", ticket(version=0)),
        ("campo interno", ticket(s3Key="fotos/x.jpg")),
        ("categoría de ingreso", ticket(datosExtraidos=datos_extraidos(categoria="NOMINA"))),
        ("método que no da un ticket", ticket(datosExtraidos=datos_extraidos(metodoPago="BIZUM"))),
        ("importe cero", ticket(datosExtraidos=datos_extraidos(importeCentimos=0))),
        ("importe con decimales", ticket(datosExtraidos=datos_extraidos(importeCentimos=15.79))),
        ("comercio vacío", ticket(datosExtraidos=datos_extraidos(comercio=""))),
        ("comercio larguísimo", ticket(datosExtraidos=datos_extraidos(comercio="x" * 61))),
        ("dato de más", ticket(datosExtraidos=datos_extraidos(nif="B00000000"))),
    ],
)
def test_rechaza_tickets_invalidos(errores_de_esquema: Errores, caso: str, datos: Any) -> None:
    assert errores_de_esquema("Ticket", datos), caso


def test_el_listado_tiene_como_mucho_100_tickets(errores_de_esquema: Errores) -> None:
    assert errores_de_esquema("ListaDeTickets", {"tickets": [ticket()], "truncado": False}) == []
    assert errores_de_esquema("ListaDeTickets", {"tickets": [ticket()] * 101, "truncado": True})


def test_el_metodo_de_pago_de_un_ticket_es_un_metodo_de_pago(openapi: dict[str, Any]) -> None:
    esquemas = openapi["components"]["schemas"]
    assert set(esquemas["MetodoPagoDeTicket"]["enum"]) <= set(esquemas["MetodoPago"]["enum"])


def test_el_listado_no_tiene_parametros(openapi: dict[str, Any]) -> None:
    # Devuelve siempre los abiertos: no hay filtro que validar ni que olvidar en el handler.
    assert "parameters" not in openapi["paths"]["/v1/tickets"]["get"]
