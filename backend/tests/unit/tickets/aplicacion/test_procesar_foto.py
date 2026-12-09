"""ProcesarFoto: lee la foto con la IA y deja el ticket PENDIENTE o FALLIDO (ADR 0025).

Cualquier evento puede llegar dos veces (CLAUDE.md 3.5): solo se procesa un ticket que siga
PROCESANDO, y la transición es condicional a la versión leída.
"""

from datetime import date

import pytest

from contextos.tickets.aplicacion.clave_de_foto import clave_de_la_foto
from contextos.tickets.aplicacion.procesar_foto import ProcesarFoto
from contextos.tickets.dominio.lectura import LecturaDeTicket
from contextos.tickets.dominio.ticket import TAMANO_MAXIMO_BYTES, Estado, Ticket
from tests.unit.tickets.dobles import (
    AlmacenFalso,
    ExtractorFalso,
    TicketsEnMemoria,
    lectura_imposible,
)
from tests.unit.tickets.fabricas import ID, INICIO, USUARIO, RelojFalso, datos_leidos

FOTO = b"\xff\xd8 una foto inventada"
CLAVE = clave_de_la_foto(USUARIO, ID)


class Caso:
    def __init__(self, extractor: ExtractorFalso | None = None) -> None:
        self.repo = TicketsEnMemoria()
        self.almacen = AlmacenFalso({CLAVE: FOTO})
        self.extractor = extractor or ExtractorFalso()
        self.procesar = ProcesarFoto(self.repo, self.almacen, self.extractor, RelojFalso())
        self.repo.items[(USUARIO, ID)] = Ticket.crear(ID, INICIO)

    @property
    def ticket(self) -> Ticket | None:
        return self.repo.obtener(USUARIO, ID)


def test_una_foto_legible_deja_el_ticket_pendiente_con_los_datos() -> None:
    caso = Caso()

    assert caso.procesar.ejecutar(USUARIO, ID) is True

    assert caso.ticket is not None
    assert (caso.ticket.estado, caso.ticket.version) == (Estado.PENDIENTE, 2)
    assert caso.ticket.datos_extraidos == datos_leidos()


def test_a_la_ia_solo_le_llega_la_imagen() -> None:
    caso = Caso()

    caso.procesar.ejecutar(USUARIO, ID)

    assert caso.extractor.recibidas == [FOTO]


def test_la_fecha_se_valida_con_el_dia_de_madrid() -> None:
    # 23:30 UTC del 10/12 son las 00:30 del 11/12 en Madrid: un ticket del 12/12 es "mañana".
    caso = Caso(ExtractorFalso(LecturaDeTicket(legible=True, fecha_impresa="12/12/2026")))
    caso.procesar = ProcesarFoto(
        caso.repo, caso.almacen, caso.extractor, RelojFalso(INICIO.replace(hour=23, minute=30))
    )

    caso.procesar.ejecutar(USUARIO, ID)

    assert caso.ticket is not None and caso.ticket.datos_extraidos is not None
    assert caso.ticket.datos_extraidos.fecha == date(2026, 12, 12)


@pytest.mark.parametrize(
    "extractor",
    [
        ExtractorFalso(LecturaDeTicket(legible=False)),
        ExtractorFalso(error=lectura_imposible()),
    ],
    ids=["ilegible", "respuesta inválida"],
)
def test_si_no_se_puede_leer_queda_fallido(extractor: ExtractorFalso) -> None:
    caso = Caso(extractor)

    assert caso.procesar.ejecutar(USUARIO, ID) is True

    assert caso.ticket is not None
    assert (caso.ticket.estado, caso.ticket.datos_extraidos) == (Estado.FALLIDO, None)


def test_una_foto_demasiado_grande_queda_fallida_sin_llamar_a_la_ia() -> None:
    caso = Caso()
    caso.almacen.fotos[CLAVE] = b"x" * (TAMANO_MAXIMO_BYTES + 1)

    caso.procesar.ejecutar(USUARIO, ID)

    assert caso.ticket is not None and caso.ticket.estado is Estado.FALLIDO
    assert caso.extractor.recibidas == []


def test_un_fallo_pasajero_de_la_ia_se_propaga_para_reintentar() -> None:
    caso = Caso(ExtractorFalso(error=TimeoutError("sin respuesta")))

    with pytest.raises(TimeoutError):
        caso.procesar.ejecutar(USUARIO, ID)

    assert caso.ticket == Ticket.crear(ID, INICIO)


def test_un_evento_repetido_no_vuelve_a_llamar_a_la_ia() -> None:
    caso = Caso()
    caso.procesar.ejecutar(USUARIO, ID)

    assert caso.procesar.ejecutar(USUARIO, ID) is False

    assert len(caso.extractor.recibidas) == 1


def test_una_foto_sin_ticket_se_borra() -> None:
    # El ticket se eliminó antes de procesar la foto (o la clave es de un ticket que no existe).
    caso = Caso()
    del caso.repo.items[(USUARIO, ID)]

    assert caso.procesar.ejecutar(USUARIO, ID) is False

    assert caso.almacen.borradas == [CLAVE]
    assert caso.extractor.recibidas == []


def test_si_la_foto_ya_no_esta_no_hace_nada() -> None:
    caso = Caso()
    del caso.almacen.fotos[CLAVE]

    assert caso.procesar.ejecutar(USUARIO, ID) is False

    assert caso.ticket == Ticket.crear(ID, INICIO)


def test_si_se_confirma_mientras_la_ia_lee_gana_la_confirmacion() -> None:
    # La persona escribió los datos a mano y confirmó: la lectura llega tarde y se descarta.
    caso = Caso()
    confirmado = Ticket.crear(ID, INICIO).confirmar(INICIO)
    caso.repo.antes_de_escribir = lambda: caso.repo.items.__setitem__((USUARIO, ID), confirmado)

    assert caso.procesar.ejecutar(USUARIO, ID) is False

    assert caso.ticket == confirmado


def test_si_se_elimina_mientras_la_ia_lee_no_lo_resucita() -> None:
    caso = Caso()
    caso.repo.antes_de_escribir = lambda: caso.repo.items.pop((USUARIO, ID))

    assert caso.procesar.ejecutar(USUARIO, ID) is False

    assert caso.ticket is None
