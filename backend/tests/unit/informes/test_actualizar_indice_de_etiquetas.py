"""ActualizarIndiceDeEtiquetas con un índice falso (ADR 0017, decisión 4)."""

import itertools
from datetime import date

import pytest

from contextos.informes.aplicacion.actualizar_indice_de_etiquetas import (
    ActualizarIndiceDeEtiquetas,
)
from contextos.informes.aplicacion.cambio_de_transaccion import (
    CambioDeTransaccion,
    Eliminada,
    Modificada,
    Registrada,
    TransaccionRecibida,
)
from contextos.informes.dominio.movimiento import Movimiento
from tests.unit.informes.falsos import (
    OTRO_USUARIO,
    USUARIO,
    IndiceEnMemoria,
    RelojFalso,
    movimiento,
)


def rec(m: Movimiento, *etiquetas: str) -> TransaccionRecibida:
    return TransaccionRecibida(m, etiquetas)


V1 = rec(movimiento(version=1), "viaje", "lisboa")
V2 = rec(movimiento(version=2, importe_centimos=999), "viaje")  # quita "lisboa"
V3 = rec(movimiento(version=3, importe_centimos=500), "viaje", "lisboa")  # la vuelve a poner

HISTORIA: list[CambioDeTransaccion] = [Registrada(V1), Modificada(V1, V2), Modificada(V2, V3)]


def aplicar(*cambios: CambioDeTransaccion, usuario: str = USUARIO) -> IndiceEnMemoria:
    indice = IndiceEnMemoria()
    caso = ActualizarIndiceDeEtiquetas(indice, RelojFalso())
    for cambio in cambios:
        caso.ejecutar(usuario, cambio)
    return indice


def importes(indice: IndiceEnMemoria, etiqueta: str) -> list[int]:
    return [e.importe_centimos for e in indice.con_etiqueta(USUARIO, etiqueta)]


def test_registrar_indexa_cada_etiqueta() -> None:
    indice = aplicar(Registrada(V1))

    assert importes(indice, "viaje") == [1250]
    assert importes(indice, "lisboa") == [1250]
    assert importes(indice, "otra") == []


def test_quitar_una_etiqueta_al_editar() -> None:
    indice = aplicar(Registrada(V1), Modificada(V1, V2))

    assert importes(indice, "viaje") == [999]
    assert importes(indice, "lisboa") == []


def test_borrar_quita_todas() -> None:
    indice = aplicar(*HISTORIA, Eliminada(V3))

    assert importes(indice, "viaje") == []
    assert importes(indice, "lisboa") == []


@pytest.mark.parametrize("orden", list(itertools.permutations(range(len(HISTORIA)))))
def test_quitar_y_volver_a_poner_en_cualquier_orden(orden: tuple[int, ...]) -> None:
    indice = aplicar(*(HISTORIA[i] for i in orden))

    assert importes(indice, "viaje") == [500]
    assert importes(indice, "lisboa") == [500]


@pytest.mark.parametrize("orden", list(itertools.permutations(range(len(HISTORIA) + 1))))
def test_con_el_borrado_en_cualquier_orden_no_queda_nada(orden: tuple[int, ...]) -> None:
    cambios = [*HISTORIA, Eliminada(V3)]

    indice = aplicar(*(cambios[i] for i in orden))

    assert importes(indice, "viaje") == []
    assert importes(indice, "lisboa") == []


def test_repetir_un_evento_no_cambia_nada() -> None:
    una_vez = aplicar(*HISTORIA)
    dos_veces = aplicar(*HISTORIA, *HISTORIA)

    assert una_vez.entradas == dos_veces.entradas


def test_mover_de_fecha_mueve_la_entrada() -> None:
    movido = rec(movimiento(version=2, fecha=date(2026, 11, 30)), "viaje")

    indice = aplicar(
        Registrada(V1), Eliminada(rec(movimiento(version=1), "viaje", "lisboa")), Registrada(movido)
    )

    assert [e.fecha for e in indice.con_etiqueta(USUARIO, "viaje")] == [date(2026, 11, 30)]
    assert importes(indice, "lisboa") == []


def test_cada_usuario_tiene_su_indice() -> None:
    indice = IndiceEnMemoria()
    caso = ActualizarIndiceDeEtiquetas(indice, RelojFalso())
    caso.ejecutar(USUARIO, Registrada(V1))

    assert indice.con_etiqueta(OTRO_USUARIO, "viaje") == []
