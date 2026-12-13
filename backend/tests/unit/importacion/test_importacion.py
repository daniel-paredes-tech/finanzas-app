"""Importacion: el plazo de procesado (mantenimiento 01, B2).

Una importación que sigue esperando el archivo o procesándolo 90 minutos después de crearse se
muestra RECHAZADA, con un motivo que dice qué hacer. No se escribe nada: si el procesador
termina después, gana el estado real. 90 minutos cubren la hora de reintentos del evento de S3
y el procesado.
"""

from datetime import UTC, datetime, timedelta

import pytest

from contextos.importacion.dominio.importacion import (
    MOTIVO_PLAZO_AGOTADO,
    PLAZO_DE_PROCESADO,
    Estado,
    Importacion,
    Informe,
)

CREADA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
ID = "11111111-1111-4111-8111-111111111111"


@pytest.mark.parametrize("estado", [Estado.ESPERANDO_ARCHIVO, Estado.PROCESANDO])
def test_dentro_del_plazo_se_ve_tal_cual(estado: Estado) -> None:
    importacion = Importacion(ID, estado, CREADA)

    assert importacion.visible_en(CREADA + PLAZO_DE_PROCESADO) == importacion


@pytest.mark.parametrize("estado", [Estado.ESPERANDO_ARCHIVO, Estado.PROCESANDO])
def test_pasado_el_plazo_se_ve_rechazada(estado: Estado) -> None:
    assert timedelta(minutes=90) == PLAZO_DE_PROCESADO
    importacion = Importacion(ID, estado, CREADA)

    visible = importacion.visible_en(CREADA + PLAZO_DE_PROCESADO + timedelta(seconds=1))

    assert visible.estado is Estado.RECHAZADA
    assert visible.informe == Informe(motivo_rechazo=MOTIVO_PLAZO_AGOTADO)
    assert "vuelve a subir" in MOTIVO_PLAZO_AGOTADO
    assert importacion.estado is estado  # la real no cambia


@pytest.mark.parametrize("estado", [Estado.COMPLETADA, Estado.RECHAZADA])
def test_las_terminadas_se_ven_tal_cual(estado: Estado) -> None:
    importacion = Importacion(ID, estado, CREADA, Informe(filas_totales=3, nuevas=3))

    assert importacion.visible_en(CREADA + timedelta(days=2)) == importacion
