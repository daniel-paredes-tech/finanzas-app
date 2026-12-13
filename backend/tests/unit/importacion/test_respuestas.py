"""La representación de una importación en la API con el plazo (mantenimiento 01, B2)."""

from datetime import UTC, datetime, timedelta

from contextos.importacion.dominio.importacion import (
    MOTIVO_PLAZO_AGOTADO,
    PLAZO_DE_PROCESADO,
    Estado,
    Importacion,
)
from contextos.importacion.entrada.respuestas import importacion_a_json
from tests.conftest import Errores

CREADA = datetime(2026, 12, 13, 10, 0, tzinfo=UTC)
ID = "11111111-1111-4111-8111-111111111111"


def test_atascada_se_ve_rechazada_por_plazo(errores_de_esquema: Errores) -> None:
    tarde = CREADA + PLAZO_DE_PROCESADO + timedelta(minutes=1)

    json = importacion_a_json(Importacion(ID, Estado.PROCESANDO, CREADA), tarde)

    assert (json["estado"], json["motivoRechazo"]) == ("RECHAZADA", MOTIVO_PLAZO_AGOTADO)
    assert errores_de_esquema("Importacion", json) == []


def test_dentro_del_plazo_se_ve_tal_cual() -> None:
    json = importacion_a_json(Importacion(ID, Estado.PROCESANDO, CREADA), CREADA)

    assert (json["estado"], json["motivoRechazo"]) == ("PROCESANDO", None)
