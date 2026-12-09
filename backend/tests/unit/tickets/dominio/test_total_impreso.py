"""El total tal como sale impreso en un ticket, en céntimos enteros (ADR 0025).

Regla: un separador seguido de exactamente dos cifras al final es el decimal; los demás, de
miles. Lo dudoso no se adivina: se descarta y la persona lo escribe en la revisión.
"""

import pytest

from contextos.tickets.dominio.total_impreso import interpretar_total


@pytest.mark.parametrize(
    ("texto", "centimos"),
    [
        ("15,79", 1579),  # el caso real
        ("15.79", 1579),
        ("15", 1500),
        ("0,50", 50),
        ("1.234,56", 123456),
        ("1,234.56", 123456),
        ("1.234", 123400),  # sin decimales: el punto es de miles
        ("123.456,78", 12345678),
        ("1.000.000,00", 100_000_000),
        ("15,79 €", 1579),
        ("€15,79", 1579),
        ("EUR 15,79", 1579),
        ("15,79 EUR", 1579),
        ("15,79 euros", 1579),
        ("  15,79  ", 1579),
        ("1 234,56", 123456),  # espacio como separador de miles
        ("1000000,00", 100_000_000),  # el máximo de transacciones
    ],
)
def test_interpreta_los_totales_de_un_ticket(texto: str, centimos: int) -> None:
    assert interpretar_total(texto) == centimos


@pytest.mark.parametrize(
    "texto",
    [
        None,
        "",
        "0,00",
        "-15,79",  # un ticket no tiene totales negativos
        "15,7",  # un decimal: ¿15,70 o un error de lectura?
        "15,799",
        "1.23,45",  # grupo de miles mal formado
        "1.234,567",
        "1,234,56",
        "1000000,01",  # pasa del máximo
        "1.234.567,89",
        "quince",
        "15,79 $",
        "١٥,٧٩",  # cifras de otro alfabeto
        "9" * 500,
    ],
)
def test_descarta_lo_que_no_es_un_total_seguro(texto: str | None) -> None:
    assert interpretar_total(texto) is None
