"""La entrada del generador (ADR 0026): `{}`, `{"mes": "YYYY-MM"}` o, desde el Scheduler,
`{"programadoPara": "<instante>"}` (revisión de arquitectura de la etapa 9, R2): el mes sale de
la hora **programada**, así que un reintento o un mensaje reinyectado de la cola de fallidos
resume el mismo mes, aunque se ejecute otro día.
"""

from typing import Any

import pytest

from compartido.mes import Mes
from contextos.resumen_ia.entrada.peticion_del_generador import PeticionNoValida, leer_mes


def test_sin_nada_el_mes_lo_pone_el_reloj() -> None:
    assert leer_mes({}) is None


def test_un_mes_explicito() -> None:
    assert leer_mes({"mes": "2026-11"}) == Mes(2026, 11)


@pytest.mark.parametrize(
    ("instante", "mes"),
    [
        ("2027-01-01T07:00:00Z", Mes(2026, 12)),  # el disparo de enero (08:00 en Madrid)
        ("2026-11-30T23:30:00Z", Mes(2026, 11)),  # ya es 1 de diciembre en Madrid
        ("2027-03-15T10:00:00+01:00", Mes(2027, 2)),  # reinyectado otro día: el mismo mes
    ],
)
def test_el_mes_sale_de_la_hora_programada(instante: str, mes: Mes) -> None:
    assert leer_mes({"programadoPara": instante}) == mes


@pytest.mark.parametrize(
    "evento",
    [
        {"programadoPara": "2027-01-01T07:00:00"},  # sin zona horaria
        {"programadoPara": "ayer"},
        {"programadoPara": 1735689600},
        {"mes": "2026-11", "programadoPara": "2027-01-01T07:00:00Z"},
        {"mes": "2026-13"},
        {"otro": 1},
        [],
        None,
    ],
)
def test_lo_demas_no_vale(evento: Any) -> None:
    with pytest.raises(PeticionNoValida):
        leer_mes(evento)
