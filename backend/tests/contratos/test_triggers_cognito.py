"""Los ejemplos de contratos/cognito/ (lo que envía Cognito a los triggers del alta) se leen como
esperan los handlers (ADR 0030)."""

import json
from pathlib import Path
from typing import Any

from plataforma.alta.entrada import eventos_cognito as ev

CARPETA = Path(__file__).parents[3] / "contratos" / "cognito"


def ejemplo(nombre: str) -> dict[str, Any]:
    datos: dict[str, Any] = json.loads((CARPETA / nombre).read_text())
    return datos


def test_pre_registro() -> None:
    evento = ejemplo("pre-registro.json")

    ev.del_pool(evento, evento["userPoolId"])
    assert ev.origen(evento) == ev.REGISTRO_DESDE_LA_WEB
    assert ev.codigo_de_invitacion(evento) == "pino-azul-rio-42"


def test_tras_confirmar() -> None:
    evento = ejemplo("tras-confirmar.json")

    assert ev.origen(evento) == ev.CONFIRMACION_DEL_REGISTRO
    confirmacion = ev.confirmacion(evento)
    assert confirmacion.usuario_id == "8a1b2c3d-0000-7000-8000-000000000001"
    assert confirmacion.email == "persona@example.com"
