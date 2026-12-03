"""Tests de ObtenerTransaccion."""

from datetime import date

import pytest

from contextos.transacciones.aplicacion.obtener_transaccion import ObtenerTransaccion
from contextos.transacciones.aplicacion.registrar_transaccion import RegistrarTransaccion
from contextos.transacciones.dominio.errores import TransaccionNoEncontrada
from tests.unit.transacciones.aplicacion.fabricas import (
    ID,
    OTRO_USUARIO,
    USUARIO,
    RelojFalso,
    datos,
)
from tests.unit.transacciones.repositorio_en_memoria import RepositorioEnMemoria


def test_devuelve_la_transaccion() -> None:
    repositorio = RepositorioEnMemoria()
    registrada = RegistrarTransaccion(repositorio, RelojFalso()).ejecutar(USUARIO, ID, datos())

    assert ObtenerTransaccion(repositorio).ejecutar(USUARIO, date(2026, 12, 3), ID) == registrada


@pytest.mark.parametrize(
    ("usuario", "fecha"),
    [
        (USUARIO, date(2026, 12, 4)),  # otra fecha: otra ruta
        (OTRO_USUARIO, date(2026, 12, 3)),  # la de otra persona: como si no existiera
    ],
)
def test_no_encontrada(usuario: str, fecha: date) -> None:
    repositorio = RepositorioEnMemoria()
    RegistrarTransaccion(repositorio, RelojFalso()).ejecutar(USUARIO, ID, datos())

    with pytest.raises(TransaccionNoEncontrada):
        ObtenerTransaccion(repositorio).ejecutar(usuario, fecha, ID)
