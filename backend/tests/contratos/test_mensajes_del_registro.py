"""Los motivos de rechazo del registro (backend) son los que la web sabe enseñar (ADR 0030).

La web solo muestra tal cual los mensajes del trigger que conoce
(`frontend/src/autenticacion/mensajes.ts`, `MENSAJES_DEL_REGISTRO`); cualquier otro sale como el
genérico. Si cambia uno de los dos lados sin el otro, la persona dejaría de ver el motivo.
"""

from pathlib import Path

import pytest

from plataforma.alta.dominio.errores import Motivo

MENSAJES_WEB = (
    Path(__file__).parents[3] / "frontend" / "src" / "autenticacion" / "mensajes.ts"
).read_text()


@pytest.mark.parametrize("motivo", list(Motivo), ids=lambda m: m.name)
def test_la_web_conoce_cada_motivo(motivo: Motivo) -> None:
    assert f'"{motivo.value}"' in MENSAJES_WEB
