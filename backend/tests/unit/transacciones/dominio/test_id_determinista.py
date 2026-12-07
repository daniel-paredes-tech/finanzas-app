"""IDs deterministas (ADR 0020, E7): los de importacion (`IMP-`) y recurrentes (`REC-`).

Los del cliente son UUID v4 (la API lo exige), así que nunca empiezan así.
"""

import pytest

from contextos.transacciones.dominio.id_determinista import (
    es_id_determinista,
    id_cuadra_con_origen,
)
from contextos.transacciones.dominio.origen import Origen


@pytest.mark.parametrize("id_", ["IMP-0f1e2d", "REC-abc-2026-12"])
def test_los_de_importacion_y_recurrentes_lo_son(id_: str) -> None:
    assert es_id_determinista(id_)


@pytest.mark.parametrize(
    "id_", ["6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f", "imp-minusculas", "IMPX-1", "XIMP-1", ""]
)
def test_los_del_cliente_no(id_: str) -> None:
    assert not es_id_determinista(id_)


UUID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"


@pytest.mark.parametrize(
    ("id_", "origen", "cuadra"),
    [
        ("IMP-0f1e2d", Origen.IMPORTACION, True),
        ("REC-abc-2026-12", Origen.RECURRENTE, True),
        (UUID, Origen.MANUAL, True),
        (UUID, Origen.PLANTILLA, True),
        (UUID, Origen.TICKET, True),
        ("REC-abc-2026-12", Origen.IMPORTACION, False),
        ("IMP-0f1e2d", Origen.RECURRENTE, False),
        (UUID, Origen.IMPORTACION, False),
        ("IMP-0f1e2d", Origen.TICKET, False),
        ("REC-abc-2026-12", Origen.MANUAL, False),
    ],
)
def test_cada_prefijo_va_con_su_origen(id_: str, origen: Origen, cuadra: bool) -> None:
    assert id_cuadra_con_origen(id_, origen) is cuadra
