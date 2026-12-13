"""La fecha tal como sale impresa en un ticket español: siempre día/mes/año (ADR 0025).

La IA copia el texto y aquí se interpreta: en la prueba del 10/12/2026, cuando el modelo
convertía la fecha, leyó 05/12/2026 como el 12 de mayo.
"""

from datetime import date

import pytest

from contextos.tickets.dominio.fecha_impresa import interpretar_fecha
from tests.unit.tickets.fabricas import HOY


@pytest.mark.parametrize(
    ("texto", "esperada"),
    [
        ("05/12/2026", date(2026, 12, 5)),  # el caso real: día/mes, nunca mes/día
        ("5/12/2026", date(2026, 12, 5)),
        ("05-12-2026", date(2026, 12, 5)),
        ("05.12.2026", date(2026, 12, 5)),
        ("05/12/26", date(2026, 12, 5)),
        ("2026-12-05", date(2026, 12, 5)),
        ("  05/12/2026  ", date(2026, 12, 5)),
        ("05/12/2026 18:42", date(2026, 12, 5)),  # con la hora detrás
        ("05/12/2026 18:42:07", date(2026, 12, 5)),
        ("11/12/2026", date(2026, 12, 11)),  # mañana: un ticket de otra zona horaria
        ("10/12/2025", date(2025, 12, 10)),  # hace un año justo
    ],
)
def test_interpreta_las_fechas_de_un_ticket(texto: str, esperada: date) -> None:
    assert interpretar_fecha(texto, HOY) == esperada


@pytest.mark.parametrize(
    "texto",
    [
        None,
        "",
        "ayer",
        "31/02/2026",  # no existe
        "12/31/2026",  # formato de EE. UU.: mes 31
        "12/12/2026",  # en el futuro (no mañana)
        "01/12/2025",  # más de un año
        "05/12/2026 hora",
        "05/12/2026 18:42 05/12/2026",
        "٠٥/١٢/٢٠٢٦",  # cifras de otro alfabeto
        "0" * 500,
    ],
)
def test_descarta_lo_que_no_es_una_fecha_creible(texto: str | None) -> None:
    assert interpretar_fecha(texto, HOY) is None
