"""El traductor del outbox de recurrentes: qué cambios piden transacción y cuáles fallan
(revisión de arquitectura de la etapa 7, R6). El caso que sí publica, contra su contrato, está en
tests/contratos/test_recurrentes.py."""

from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from compartido.eventos import TipoDeCambio
from compartido.mes import Mes
from contextos.recurrentes.dominio.recurrente import Recurrente
from contextos.recurrentes.infraestructura import item_recurrente
from contextos.recurrentes.publicacion.traductor import RecurrenteCorrupto, traducir
from tests.unit.recurrentes.fabricas import ID, INICIO, USUARIO, datos

SIN_MARCA = Recurrente.crear(ID, datos(), INICIO)
MARCADO = replace(
    SIN_MARCA, ultimo_mes_generado=Mes(2026, 12), ultima_fecha_generada=date(2026, 12, 1), version=2
)


def imagen(recurrente: Recurrente) -> dict[str, Any]:
    return item_recurrente.a_item(USUARIO, recurrente)


@pytest.mark.parametrize(
    ("tipo", "nueva", "vieja"),
    [
        (TipoDeCambio.INSERT, imagen(SIN_MARCA), None),  # alta: sin marca
        (TipoDeCambio.REMOVE, None, imagen(MARCADO)),  # borrado
        (TipoDeCambio.MODIFY, imagen(MARCADO), imagen(MARCADO)),  # la marca no cambia
        (TipoDeCambio.MODIFY, imagen(SIN_MARCA.editar(datos(), INICIO)), imagen(SIN_MARCA)),
    ],
    ids=["alta", "borrado", "edición con marca", "edición sin marca"],
)
def test_no_piden_transaccion(
    tipo: TipoDeCambio, nueva: dict[str, Any] | None, vieja: dict[str, Any] | None
) -> None:
    assert traducir(tipo, nueva, vieja) is None


def test_la_marca_nueva_si() -> None:
    evento = traducir(TipoDeCambio.MODIFY, imagen(MARCADO), imagen(SIN_MARCA))

    assert evento is not None
    assert evento.datos["solicitud"]["id"] == f"REC-{ID}-2026-12"
    assert evento.datos["solicitud"]["etiquetas"] == []


def test_la_solicitud_lleva_las_etiquetas_del_recurrente() -> None:
    con_etiquetas = replace(MARCADO, datos=datos(etiquetas=["casa", "luz"]))

    evento = traducir(TipoDeCambio.MODIFY, imagen(con_etiquetas), imagen(SIN_MARCA))

    assert evento is not None
    assert evento.datos["solicitud"]["etiquetas"] == ["casa", "luz"]


def test_una_imagen_v1_pide_la_transaccion_sin_etiquetas() -> None:
    """Un recurrente guardado antes de las etiquetas (schemaVersion 1) sigue generando."""
    v1 = {k: v for k, v in imagen(MARCADO).items() if k != "etiquetas"} | {"schemaVersion": 1}

    evento = traducir(TipoDeCambio.MODIFY, v1, imagen(SIN_MARCA))

    assert evento is not None
    assert evento.datos["solicitud"]["etiquetas"] == []


@pytest.mark.parametrize(
    ("nueva", "vieja"),
    [
        (None, imagen(SIN_MARCA)),
        (imagen(MARCADO), None),
        (imagen(MARCADO) | {"schemaVersion": 9}, imagen(SIN_MARCA)),  # de un código más nuevo
        (imagen(MARCADO) | {"importeCentimos": 0}, imagen(SIN_MARCA)),
        (imagen(MARCADO) | {"ultimoMesGenerado": 202612}, imagen(SIN_MARCA)),
        (imagen(MARCADO) | {"PK": "USER#"}, imagen(SIN_MARCA)),
    ],
    ids=["sin nueva", "sin vieja", "esquema futuro", "importe", "marca no texto", "PK sin usuario"],
)
def test_un_modify_corrupto_falla_sin_valores(
    nueva: dict[str, Any] | None, vieja: dict[str, Any] | None
) -> None:
    with pytest.raises(RecurrenteCorrupto) as error:
        traducir(TipoDeCambio.MODIFY, nueva, vieja)

    assert "80000" not in str(error.value) and USUARIO not in str(error.value)
