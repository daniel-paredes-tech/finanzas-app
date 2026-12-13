"""La representación de un ticket en la API con el plazo de procesado (mantenimiento 01, B2)."""

from datetime import timedelta

from contextos.tickets.dominio.ticket import PLAZO_DE_PROCESADO, Ticket
from contextos.tickets.entrada.respuestas import lista_a_json, ticket_a_json
from tests.conftest import Errores
from tests.unit.tickets.fabricas import ID, INICIO


def test_procesando_dentro_del_plazo(errores_de_esquema: Errores) -> None:
    json = ticket_a_json(Ticket.crear(ID, INICIO), INICIO + timedelta(minutes=1))

    assert (json["estado"], json["motivo"]) == ("PROCESANDO", None)
    assert errores_de_esquema("Ticket", json) == []


def test_atascado_se_ve_fallido_por_plazo(errores_de_esquema: Errores) -> None:
    tarde = INICIO + PLAZO_DE_PROCESADO + timedelta(minutes=1)

    json = ticket_a_json(Ticket.crear(ID, INICIO), tarde)
    lista = lista_a_json([Ticket.crear(ID, INICIO)], False, tarde)

    assert (json["estado"], json["motivo"]) == ("FALLIDO", "PLAZO_AGOTADO")
    assert json["version"] == 1  # la versión real: descartar con If-Match "1" funciona
    assert errores_de_esquema("Ticket", json) == []
    assert errores_de_esquema("ListaDeTickets", lista) == []
