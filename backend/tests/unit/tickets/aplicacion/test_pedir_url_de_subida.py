"""PedirUrlDeSubida: crea el ticket y gasta una foto del cupo, juntos (ADR 0024)."""

from datetime import UTC, date, datetime

import pytest

from contextos.tickets.aplicacion.clave_de_foto import clave_de_la_foto
from contextos.tickets.aplicacion.pedir_url_de_subida import PedirUrlDeSubida
from contextos.tickets.dominio.errores import CupoDeFotosAgotado, TicketYaExiste
from contextos.tickets.dominio.ticket import LIMITE_DIARIO, TAMANO_MAXIMO_BYTES, Estado
from tests.unit.tickets.dobles import AlmacenFalso, TicketsEnMemoria
from tests.unit.tickets.fabricas import ID, INICIO, OTRO_USUARIO, USUARIO, RelojFalso, id_numero


def caso(
    repo: TicketsEnMemoria | None = None, inicio: datetime = INICIO
) -> tuple[PedirUrlDeSubida, TicketsEnMemoria]:
    repo = repo or TicketsEnMemoria()
    return PedirUrlDeSubida(repo, AlmacenFalso(), RelojFalso(inicio)), repo


def test_crea_el_ticket_procesando_y_da_la_url_de_su_clave() -> None:
    pedir, repo = caso()

    ticket, url = pedir.ejecutar(USUARIO, ID)

    assert (ticket.id, ticket.estado, ticket.version) == (ID, Estado.PROCESANDO, 1)
    assert repo.obtener(USUARIO, ID) == ticket
    assert url.campos["key"] == clave_de_la_foto(USUARIO, ID)
    assert url.campos["tamano"] == str(TAMANO_MAXIMO_BYTES)


def test_gasta_una_foto_del_cupo_del_dia_utc() -> None:
    pedir, repo = caso(inicio=datetime(2026, 12, 10, 23, 30, tzinfo=UTC))  # 00:30 en Madrid

    pedir.ejecutar(USUARIO, ID)

    assert repo.cupos == {(USUARIO, date(2026, 12, 10)): 1}


def test_la_foto_11_del_dia_da_cupo_agotado_con_los_segundos_hasta_el_cambio() -> None:
    pedir, repo = caso(inicio=datetime(2026, 12, 10, 23, 0, tzinfo=UTC))
    for n in range(LIMITE_DIARIO):
        pedir.ejecutar(USUARIO, id_numero(n))

    with pytest.raises(CupoDeFotosAgotado) as error:
        pedir.ejecutar(USUARIO, id_numero(99))

    # El reloj avanza un minuto por llamada: la undécima es a las 23:10.
    assert error.value.reintentar_en_segundos == 50 * 60
    assert repo.obtener(USUARIO, id_numero(99)) is None


def test_el_cupo_es_de_cada_persona() -> None:
    pedir, repo = caso()
    for n in range(LIMITE_DIARIO):
        pedir.ejecutar(USUARIO, id_numero(n))

    pedir.ejecutar(OTRO_USUARIO, ID)

    assert repo.obtener(OTRO_USUARIO, ID) is not None


def test_un_id_repetido_da_conflicto_sin_gastar_cupo() -> None:
    pedir, repo = caso()
    pedir.ejecutar(USUARIO, ID)

    with pytest.raises(TicketYaExiste):
        pedir.ejecutar(USUARIO, ID)

    assert sum(repo.cupos.values()) == 1
