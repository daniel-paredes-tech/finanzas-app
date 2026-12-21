"""`leer_solicitud` con el origen nuevo `finanzas.portabilidad` (mejora 05, plan 12.1; ADR 0005
enmendado y ADR 0036).

Lo que cambia en `contextos.transacciones.entrada.evento_solicitud`:
- `finanzas.portabilidad` acepta los 5 orígenes (cada uno con la regla de id de su origen la aplica
  el caso de uso, no este lector).
- `origenId` es obligatorio salvo en `MANUAL`, que solo puede pedir portabilidad: entonces
  `SolicitudLeida.origen_id` es `None`.
- `SolicitudLeida.desde_portabilidad` (bool) avisa al caso de uso de quién pide.
- Con `finanzas.importacion` y `finanzas.recurrentes` nada cambia: su origen sigue fijado y su
  `origenId` sigue siendo obligatorio (regresión).
"""

from typing import Any

import pytest

from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.entrada.evento_solicitud import SolicitudNoValida, leer_solicitud

USUARIO = "a1b2c3d4-0000-7000-8000-000000000001"
UUID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"
PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
IMP = "IMP-" + "0f" * 32
REC = f"REC-{PLANTILLA}-2026-12"


def solicitud(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": UUID,
        "fecha": "2026-11-28",
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "moneda": "EUR",
        "categoria": "OTROS_GASTOS",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["viaje"],
        "origen": "MANUAL",
        "nota": "Cena",
    }
    return base | cambios


def sin_origen_id(datos: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in datos.items() if k != "origenId"}


def evento(sol: dict[str, Any], source: str = "finanzas.portabilidad") -> dict[str, Any]:
    return {
        "detail-type": "TransaccionSolicitada",
        "source": source,
        "detail": {
            "version": 1,
            "idEvento": "e-1",
            "ocurridoEn": "2026-12-20T10:00:00Z",
            "correlationId": "c-1",
            "usuarioId": USUARIO,
            "solicitud": sol,
        },
    }


@pytest.mark.parametrize(
    ("origen", "extra"),
    [
        ("MANUAL", {}),
        ("PLANTILLA", {"origenId": PLANTILLA}),
        ("RECURRENTE", {"id": REC, "origenId": PLANTILLA}),
        ("TICKET", {"origenId": UUID}),
        ("IMPORTACION", {"id": IMP, "origenId": PLANTILLA}),
    ],
)
def test_portabilidad_acepta_los_cinco_origenes(origen: str, extra: dict[str, Any]) -> None:
    leida = leer_solicitud(evento(solicitud(origen=origen, **extra)))

    assert leida.origen is Origen[origen]
    assert leida.id == extra.get("id", UUID)
    assert leida.desde_portabilidad is True
    assert leida.datos.nota == "Cena"
    assert leida.correlation_id == "c-1"


def test_una_manual_de_portabilidad_no_tiene_origen_id() -> None:
    assert leer_solicitud(evento(solicitud())).origen_id is None


@pytest.mark.parametrize(
    ("caso", "sol"),
    [
        ("PLANTILLA sin origenId", solicitud(origen="PLANTILLA")),
        ("RECURRENTE sin origenId", solicitud(origen="RECURRENTE", id=REC)),
        ("IMPORTACION sin origenId", solicitud(origen="IMPORTACION", id=IMP)),
        ("origen desconocido", solicitud(origen="OTRO")),
        ("origenId no es un texto", solicitud(origen="PLANTILLA", origenId=5)),
    ],
)
def test_portabilidad_exige_origen_id_salvo_en_manual(caso: str, sol: dict[str, Any]) -> None:
    with pytest.raises(SolicitudNoValida):
        leer_solicitud(evento(sol))


def test_una_manual_con_origen_id_no_vale() -> None:
    """El contrato dice que `MANUAL` no lleva `origenId`: lo que sobra se rechaza."""
    with pytest.raises(SolicitudNoValida):
        leer_solicitud(evento(solicitud(origenId=PLANTILLA)))


def test_los_errores_no_llevan_valores_de_la_persona() -> None:
    with pytest.raises(SolicitudNoValida) as error:
        leer_solicitud(evento(solicitud(nota="SECRETO-731", importeCentimos=0)))

    assert "SECRETO" not in str(error.value) and "731" not in str(error.value)


# --- Regresión: lo de siempre sigue igual -----------------------------------------------------


def test_importacion_sigue_pidiendo_solo_importacion_y_con_origen_id() -> None:
    sol = solicitud(origen="IMPORTACION", id=IMP, origenId=PLANTILLA)

    leida = leer_solicitud(evento(sol, source="finanzas.importacion"))

    assert leida.origen is Origen.IMPORTACION and leida.origen_id == PLANTILLA
    assert leida.desde_portabilidad is False


@pytest.mark.parametrize("source", ["finanzas.importacion", "finanzas.recurrentes"])
def test_importacion_y_recurrentes_no_pueden_pedir_manual(source: str) -> None:
    with pytest.raises(SolicitudNoValida):
        leer_solicitud(evento(solicitud(origen="MANUAL"), source=source))


def test_importacion_y_recurrentes_siguen_exigiendo_origen_id() -> None:
    sol = sin_origen_id(solicitud(origen="IMPORTACION", id=IMP, origenId=PLANTILLA))
    with pytest.raises(SolicitudNoValida):
        leer_solicitud(evento(sol, source="finanzas.importacion"))


def test_recurrentes_con_origen_importacion_sigue_fallando() -> None:
    sol = solicitud(origen="IMPORTACION", id=IMP, origenId=PLANTILLA)
    with pytest.raises(SolicitudNoValida):
        leer_solicitud(evento(sol, source="finanzas.recurrentes"))


def test_otro_source_sigue_sin_valer() -> None:
    with pytest.raises(SolicitudNoValida):
        leer_solicitud(evento(solicitud(), source="finanzas.tickets"))
