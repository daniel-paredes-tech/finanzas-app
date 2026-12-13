"""DatosExtraidos se valida también al construirlo (p. ej. al leerlo de la tabla), no solo al
interpretar la IA: un ítem corrupto no debe llegar a la API como si fuera bueno."""

from datetime import date
from typing import Any

import pytest

from contextos.tickets.dominio.datos_extraidos import DatosExtraidos
from contextos.tickets.dominio.errores import TicketInvalido
from tests.unit.tickets.fabricas import datos_leidos


def campos_con_error(**cambios: Any) -> list[str]:
    with pytest.raises(TicketInvalido) as error:
        datos_leidos(**cambios)
    return [e.campo for e in error.value.errores]


def test_datos_completos_y_vacios_son_validos() -> None:
    assert datos_leidos().importe_centimos == 1579
    assert DatosExtraidos() == DatosExtraidos(None, None, None, None, None)


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"fecha": "2026-12-05"}, "fecha"),
        ({"importe_centimos": 0}, "importe_centimos"),
        ({"importe_centimos": 100_000_001}, "importe_centimos"),
        ({"importe_centimos": 15.79}, "importe_centimos"),
        ({"importe_centimos": True}, "importe_centimos"),
        ({"categoria": "ALIMENTACION"}, "categoria"),  # texto, no la enumeración
        ({"metodo_pago": "TARJETA"}, "metodo_pago"),
        ({"comercio": ""}, "comercio"),
        ({"comercio": "x" * 61}, "comercio"),
        ({"comercio": " Tienda"}, "comercio"),
        ({"comercio": "Tienda\nEjemplo"}, "comercio"),
    ],
)
def test_rechaza_datos_invalidos(cambios: dict[str, Any], campo: str) -> None:
    assert campos_con_error(**cambios) == [campo]


def test_junta_todos_los_errores() -> None:
    assert campos_con_error(importe_centimos=0, comercio="") == ["importe_centimos", "comercio"]


def test_los_errores_no_llevan_el_valor() -> None:
    # Pueden acabar en los logs: son datos de una persona (docs/producto.md, "Privacidad").
    with pytest.raises(TicketInvalido) as error:
        datos_leidos(comercio="Tienda\nSecreta", fecha=date(2026, 12, 5))
    assert "Secreta" not in str(error.value)
