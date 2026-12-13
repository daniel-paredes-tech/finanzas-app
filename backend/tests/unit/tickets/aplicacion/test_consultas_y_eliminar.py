"""ListarTickets, ObtenerTicket y EliminarTicket (ADR 0024)."""

from datetime import timedelta

import pytest

from contextos.tickets.aplicacion.clave_de_foto import clave_de_la_foto
from contextos.tickets.aplicacion.eliminar_ticket import EliminarTicket
from contextos.tickets.aplicacion.listar_tickets import TOPE_DE_LA_LISTA, ListarTickets
from contextos.tickets.aplicacion.obtener_ticket import ObtenerTicket
from contextos.tickets.dominio.errores import TicketNoEncontrado, VersionDistinta
from contextos.tickets.dominio.ticket import Ticket
from tests.unit.tickets.dobles import AlmacenFalso, TicketsEnMemoria
from tests.unit.tickets.fabricas import (
    ID,
    INICIO,
    OTRO_USUARIO,
    USUARIO,
    datos_leidos,
    id_numero,
)


def guardar(repo: TicketsEnMemoria, usuario: str, ticket: Ticket) -> Ticket:
    repo.items[(usuario, ticket.id)] = ticket
    return ticket


def test_lista_los_abiertos_del_mas_reciente_al_mas_antiguo() -> None:
    repo = TicketsEnMemoria()
    antiguo = guardar(repo, USUARIO, Ticket.crear(id_numero(1), INICIO))
    reciente = guardar(repo, USUARIO, Ticket.crear(id_numero(2), INICIO + timedelta(hours=1)))
    a_medias = Ticket.crear(id_numero(3), INICIO + timedelta(minutes=30))
    fallido = guardar(repo, USUARIO, a_medias.fallido(INICIO + timedelta(hours=2)))
    leido = Ticket.crear(id_numero(4), INICIO).leido(datos_leidos(), INICIO)
    guardar(repo, USUARIO, leido.confirmar(INICIO))
    guardar(repo, OTRO_USUARIO, Ticket.crear(id_numero(5), INICIO))

    tickets, truncado = ListarTickets(repo).ejecutar(USUARIO)

    assert tickets == [reciente, fallido, antiguo]
    assert truncado is False


def test_la_lista_tiene_un_tope_y_lo_dice() -> None:
    repo = TicketsEnMemoria()
    for n in range(TOPE_DE_LA_LISTA + 1):
        guardar(repo, USUARIO, Ticket.crear(id_numero(n), INICIO + timedelta(minutes=n)))

    tickets, truncado = ListarTickets(repo).ejecutar(USUARIO)

    assert len(tickets) == TOPE_DE_LA_LISTA
    assert truncado is True
    assert tickets[-1].id == id_numero(1)  # falta el más antiguo


def test_obtener_uno_propio_y_no_el_de_otra_persona() -> None:
    repo = TicketsEnMemoria()
    ticket = guardar(repo, USUARIO, Ticket.crear(ID, INICIO))

    assert ObtenerTicket(repo).ejecutar(USUARIO, ID) == ticket
    with pytest.raises(TicketNoEncontrado):
        ObtenerTicket(repo).ejecutar(OTRO_USUARIO, ID)


def test_eliminar_borra_el_ticket_y_su_foto() -> None:
    repo, almacen = TicketsEnMemoria(), AlmacenFalso({clave_de_la_foto(USUARIO, ID): b"foto"})
    guardar(repo, USUARIO, Ticket.crear(ID, INICIO))

    EliminarTicket(repo, almacen).ejecutar(USUARIO, ID, version_esperada=1)

    assert repo.obtener(USUARIO, ID) is None
    assert almacen.fotos == {}


def test_eliminar_con_una_version_antigua_no_borra_nada() -> None:
    repo, almacen = TicketsEnMemoria(), AlmacenFalso({clave_de_la_foto(USUARIO, ID): b"foto"})
    guardar(repo, USUARIO, Ticket.crear(ID, INICIO).fallido(INICIO))

    with pytest.raises(VersionDistinta):
        EliminarTicket(repo, almacen).ejecutar(USUARIO, ID, version_esperada=1)

    assert repo.obtener(USUARIO, ID) is not None
    assert almacen.borradas == []


def test_eliminar_el_de_otra_persona_no_lo_encuentra() -> None:
    repo, almacen = TicketsEnMemoria(), AlmacenFalso()
    guardar(repo, USUARIO, Ticket.crear(ID, INICIO))

    with pytest.raises(TicketNoEncontrado):
        EliminarTicket(repo, almacen).ejecutar(OTRO_USUARIO, ID, version_esperada=1)

    assert almacen.borradas == []
