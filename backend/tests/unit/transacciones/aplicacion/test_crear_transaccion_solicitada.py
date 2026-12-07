"""Caso de uso: crear la transacción que pide otro contexto (ADR 0005 y 0020)."""

from datetime import date

import pytest

from contextos.transacciones.aplicacion.crear_transaccion_solicitada import (
    CrearTransaccionSolicitada,
    OrigenNoSolicitable,
)
from contextos.transacciones.aplicacion.eliminar_transaccion import EliminarTransaccion
from contextos.transacciones.aplicacion.repositorio import ResultadoDeSolicitud
from contextos.transacciones.dominio.origen import Origen
from tests.unit.transacciones.aplicacion.fabricas import INICIO, USUARIO, RelojFalso, datos
from tests.unit.transacciones.repositorio_en_memoria import RepositorioEnMemoria

ID = "IMP-0f1e2d3c4b5a69788796a5b4c3d2e1f00f1e2d3c4b5a69788796a5b4c3d2e1f0"
IMPORTACION = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
DIA = date(2026, 12, 3)


def crear(repositorio: RepositorioEnMemoria, **cambios: object) -> ResultadoDeSolicitud:
    caso = CrearTransaccionSolicitada(repositorio, RelojFalso())
    argumentos: dict[str, object] = {
        "usuario_id": USUARIO,
        "id_": ID,
        "datos": datos(nota="SUPERMERCADO"),
        "origen": Origen.IMPORTACION,
        "origen_id": IMPORTACION,
    }
    return caso.ejecutar(**(argumentos | cambios))  # type: ignore[arg-type]


def test_crea_la_transaccion_con_su_origen() -> None:
    repositorio = RepositorioEnMemoria()

    assert crear(repositorio) is ResultadoDeSolicitud.CREADA

    creada = repositorio.obtener(USUARIO, DIA, ID)
    assert creada is not None
    assert (creada.origen, creada.origen_id, creada.version) == (Origen.IMPORTACION, IMPORTACION, 1)
    assert creada.datos.nota == "SUPERMERCADO"
    assert creada.creado_en == INICIO


def test_una_solicitud_repetida_no_duplica_ni_es_un_error() -> None:
    repositorio = RepositorioEnMemoria()
    crear(repositorio)

    assert crear(repositorio) is ResultadoDeSolicitud.YA_EXISTIA
    assert len(repositorio.items) == 1


def test_lo_borrado_a_proposito_no_se_recrea() -> None:
    repositorio = RepositorioEnMemoria()
    crear(repositorio)
    EliminarTransaccion(repositorio).ejecutar(USUARIO, DIA, ID, 1)

    assert crear(repositorio) is ResultadoDeSolicitud.BORRADA_A_PROPOSITO
    assert repositorio.items == {}


@pytest.mark.parametrize("origen", [Origen.MANUAL, Origen.PLANTILLA])
def test_solo_se_piden_transacciones_de_recurrentes_o_de_importacion(origen: Origen) -> None:
    """ADR 0005: MANUAL y PLANTILLA solo llegan por la API."""
    with pytest.raises(OrigenNoSolicitable):
        crear(RepositorioEnMemoria(), origen=origen)


def test_un_id_que_no_es_determinista_no_se_acepta() -> None:
    """Sin un ID determinista, la marca de borrado no funcionaría (ADR 0020, D4)."""
    with pytest.raises(OrigenNoSolicitable):
        crear(RepositorioEnMemoria(), id_="6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f")
