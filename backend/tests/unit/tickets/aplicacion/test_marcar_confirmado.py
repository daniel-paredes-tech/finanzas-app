"""MarcarConfirmado: el consumidor de `TransaccionRegistrada` con `origen = TICKET` (ADR 0024).

Naturalmente idempotente: un evento repetido encuentra el ticket ya confirmado y no hace nada.
"""

from contextos.tickets.aplicacion.marcar_confirmado import MarcarConfirmado
from contextos.tickets.dominio.ticket import Estado, Ticket
from tests.unit.tickets.dobles import TicketsEnMemoria
from tests.unit.tickets.fabricas import ID, INICIO, OTRO_USUARIO, USUARIO, RelojFalso, datos_leidos


def caso(ticket: Ticket | None) -> tuple[MarcarConfirmado, TicketsEnMemoria]:
    repo = TicketsEnMemoria()
    if ticket is not None:
        repo.items[(USUARIO, ID)] = ticket
    return MarcarConfirmado(repo, RelojFalso()), repo


def test_confirma_un_ticket_pendiente() -> None:
    marcar, repo = caso(Ticket.crear(ID, INICIO).leido(datos_leidos(), INICIO))

    assert marcar.ejecutar(USUARIO, ID) is True

    confirmado = repo.obtener(USUARIO, ID)
    assert confirmado is not None
    assert (confirmado.estado, confirmado.version) == (Estado.CONFIRMADO, 3)


def test_un_evento_repetido_no_hace_nada() -> None:
    marcar, repo = caso(Ticket.crear(ID, INICIO).leido(datos_leidos(), INICIO))
    marcar.ejecutar(USUARIO, ID)
    escrituras = repo.escrituras

    assert marcar.ejecutar(USUARIO, ID) is False

    assert repo.escrituras == escrituras


def test_un_ticket_que_ya_no_existe_no_es_un_error() -> None:
    marcar, _ = caso(None)

    assert marcar.ejecutar(USUARIO, ID) is False


def test_solo_el_ticket_de_esa_persona() -> None:
    marcar, repo = caso(Ticket.crear(ID, INICIO))

    assert marcar.ejecutar(OTRO_USUARIO, ID) is False

    assert repo.obtener(USUARIO, ID) == Ticket.crear(ID, INICIO)


def test_si_el_procesador_escribe_a_la_vez_reintenta_y_confirma() -> None:
    # Llega la confirmación mientras la IA termina de leer: la primera escritura pierde la
    # carrera (versión distinta) y la segunda confirma el ticket ya leído.
    procesando = Ticket.crear(ID, INICIO)
    marcar, repo = caso(procesando)
    leido = procesando.leido(datos_leidos(), INICIO)
    repo.antes_de_escribir = lambda: repo.items.__setitem__((USUARIO, ID), leido)

    assert marcar.ejecutar(USUARIO, ID) is True

    confirmado = repo.obtener(USUARIO, ID)
    assert confirmado is not None
    assert confirmado.estado is Estado.CONFIRMADO
    assert confirmado.datos_extraidos == datos_leidos()
