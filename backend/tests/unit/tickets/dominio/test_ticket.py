"""El ticket y sus estados (ADR 0024):

    PROCESANDO ──leido──► PENDIENTE ──confirmar──► CONFIRMADO
        │                                              ▲
        └──fallido──► FALLIDO ──────confirmar──────────┘

CONFIRMADO es definitivo: un mensaje repetido del procesador no lo cambia.
"""

from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest

from contextos.tickets.dominio.errores import TicketInvalido, TransicionNoPermitida
from contextos.tickets.dominio.ticket import (
    DIAS_DE_VIDA,
    PLAZO_DE_PROCESADO,
    Estado,
    EstadoVisible,
    MotivoDeFallo,
    Ticket,
)
from tests.unit.tickets.fabricas import ID, INICIO, datos_leidos

DESPUES = INICIO + timedelta(seconds=5)


def nuevo() -> Ticket:
    return Ticket.crear(ID, INICIO)


def test_un_ticket_nuevo_esta_procesando_sin_datos() -> None:
    ticket = nuevo()

    assert (ticket.estado, ticket.datos_extraidos, ticket.version) == (Estado.PROCESANDO, None, 1)
    assert ticket.creado_en == ticket.actualizado_en == INICIO


def test_leido_pasa_a_pendiente_con_los_datos() -> None:
    leido = nuevo().leido(datos_leidos(), DESPUES)

    assert (leido.estado, leido.datos_extraidos, leido.version) == (
        Estado.PENDIENTE,
        datos_leidos(),
        2,
    )
    assert (leido.creado_en, leido.actualizado_en) == (INICIO, DESPUES)


def test_fallido_pasa_a_fallido_sin_datos() -> None:
    fallido = nuevo().fallido(DESPUES)

    assert (fallido.estado, fallido.datos_extraidos, fallido.version) == (Estado.FALLIDO, None, 2)


@pytest.mark.parametrize("desde", ["pendiente", "fallido", "procesando"])
def test_se_confirma_desde_cualquier_estado_abierto(desde: str) -> None:
    # Desde FALLIDO o PROCESANDO: la persona escribió los datos a mano. La transacción ya existe,
    # así que el ticket debe quedar confirmado sea cual sea su estado.
    tickets = {
        "pendiente": nuevo().leido(datos_leidos(), DESPUES),
        "fallido": nuevo().fallido(DESPUES),
        "procesando": nuevo(),
    }
    antes = tickets[desde]

    confirmado = antes.confirmar(DESPUES + timedelta(seconds=1))

    assert confirmado.estado is Estado.CONFIRMADO
    assert confirmado.datos_extraidos == antes.datos_extraidos
    assert confirmado.version == antes.version + 1


def test_confirmado_es_definitivo() -> None:
    confirmado = nuevo().leido(datos_leidos(), DESPUES).confirmar(DESPUES)

    with pytest.raises(TransicionNoPermitida):
        confirmado.confirmar(DESPUES)
    with pytest.raises(TransicionNoPermitida):
        confirmado.leido(datos_leidos(), DESPUES)
    with pytest.raises(TransicionNoPermitida):
        confirmado.fallido(DESPUES)


@pytest.mark.parametrize("estado", ["pendiente", "fallido"])
def test_solo_se_lee_una_vez(estado: str) -> None:
    leido = nuevo().leido(datos_leidos(), DESPUES)
    ticket = leido if estado == "pendiente" else nuevo().fallido(DESPUES)
    with pytest.raises(TransicionNoPermitida):
        ticket.leido(datos_leidos(), DESPUES)
    with pytest.raises(TransicionNoPermitida):
        ticket.fallido(DESPUES)


def test_caduca_a_los_30_dias_como_la_foto() -> None:
    assert DIAS_DE_VIDA == 30
    assert nuevo().expira_en == int((INICIO + timedelta(days=30)).timestamp())


def campos_con_error(**cambios: Any) -> list[str]:
    with pytest.raises(TicketInvalido) as error:
        replace(nuevo(), **cambios)
    return [e.campo for e in error.value.errores]


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"id": "123"}, "id"),
        ({"id": ID.upper()}, "id"),
        ({"version": 0}, "version"),
        ({"version": True}, "version"),
        ({"creado_en": INICIO.replace(tzinfo=None)}, "creado_en"),
        ({"actualizado_en": INICIO - timedelta(seconds=1)}, "actualizado_en"),
        ({"datos_extraidos": datos_leidos()}, "datos_extraidos"),  # PROCESANDO sin datos
        ({"estado": Estado.PENDIENTE}, "datos_extraidos"),  # PENDIENTE con datos
        ({"estado": "PENDIENTE"}, "estado"),
    ],
)
def test_rechaza_tickets_incoherentes(cambios: dict[str, Any], campo: str) -> None:
    assert campo in campos_con_error(**cambios)


def test_estados_abiertos() -> None:
    abiertos = {e for e in Estado if e.abierto}
    assert abiertos == {Estado.PROCESANDO, Estado.PENDIENTE, Estado.FALLIDO}


# --- Estado visible: el plazo de procesado (mantenimiento 01, B2) --------------------------


def test_procesando_dentro_del_plazo_se_ve_procesando() -> None:
    ticket = Ticket.crear(ID, INICIO)

    visible = ticket.estado_visible(INICIO + PLAZO_DE_PROCESADO)

    assert visible == EstadoVisible(Estado.PROCESANDO, None)


def test_procesando_pasado_el_plazo_se_ve_fallido_por_plazo() -> None:
    """Algo se perdió (un mensaje, un error que agotó los reintentos): sin esto, el ticket se
    quedaría PROCESANDO para siempre. No se escribe nada: si la lectura termina después, gana."""
    assert timedelta(minutes=30) == PLAZO_DE_PROCESADO
    ticket = Ticket.crear(ID, INICIO)

    visible = ticket.estado_visible(INICIO + PLAZO_DE_PROCESADO + timedelta(seconds=1))

    assert visible == EstadoVisible(Estado.FALLIDO, MotivoDeFallo.PLAZO_AGOTADO)
    assert ticket.estado is Estado.PROCESANDO  # el ticket real no cambia


@pytest.mark.parametrize("hacer", ["leido", "fallido", "confirmar"])
def test_los_demas_estados_se_ven_tal_cual(hacer: str) -> None:
    ticket = Ticket.crear(ID, INICIO)
    otro = (
        ticket.leido(datos_leidos(), INICIO) if hacer == "leido" else getattr(ticket, hacer)(INICIO)
    )

    visible = otro.estado_visible(INICIO + timedelta(days=5))

    assert visible == EstadoVisible(otro.estado, None)
