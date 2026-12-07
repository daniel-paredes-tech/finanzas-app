"""IDs deterministas (ADR 0020, E7): los de importacion (`IMP-`) y recurrentes (`REC-`).

Los del cliente son UUID v4 (la API lo exige), así que nunca empiezan así.
"""

import pytest

from contextos.transacciones.dominio.id_determinista import es_id_determinista


@pytest.mark.parametrize("id_", ["IMP-0f1e2d", "REC-abc-2026-12"])
def test_los_de_importacion_y_recurrentes_lo_son(id_: str) -> None:
    assert es_id_determinista(id_)


@pytest.mark.parametrize(
    "id_", ["6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f", "imp-minusculas", "IMPX-1", "XIMP-1", ""]
)
def test_los_del_cliente_no(id_: str) -> None:
    assert not es_id_determinista(id_)
