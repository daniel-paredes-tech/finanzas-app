"""Validación en el borde de los eventos que consume el contador de usos (ADR 0018)."""

from typing import Any

import pytest

from contextos.plantillas.aplicacion.actualizar_usos_de_plantilla import UsoEliminado, UsoRegistrado
from contextos.plantillas.dominio.uso import UsoDePlantilla
from contextos.plantillas.entrada.eventos_de_uso import EventoNoValido, leer_uso

USUARIO = "a1b2c3d4-0000-7000-8000-000000000001"
PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
TX = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"


def transaccion(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": TX,
        "fecha": "2026-12-03",
        "version": 2,
        "tipo": "GASTO",
        "importeCentimos": 150,
        "moneda": "EUR",
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": [],
        "origen": "PLANTILLA",
        "origenId": PLANTILLA,
    }
    return base | cambios


def evento(tipo: str = "TransaccionRegistrada", **cambios_detail: Any) -> dict[str, Any]:
    detail: dict[str, Any] = {
        "version": 1,
        "idEvento": "e-1",
        "ocurridoEn": "2026-12-03T10:00:00Z",
        "correlationId": "c-1",
        "usuarioId": USUARIO,
        "transaccion": transaccion(),
    }
    return {
        "source": "finanzas.transacciones",
        "detail-type": tipo,
        "detail": detail | cambios_detail,
    }


ESPERADO = UsoDePlantilla(id_plantilla=PLANTILLA, id_transaccion=TX, version_tx=2)


def test_una_transaccion_registrada_desde_una_plantilla() -> None:
    assert leer_uso(evento()) == (USUARIO, UsoRegistrado(ESPERADO))


def test_una_transaccion_eliminada_que_venia_de_una_plantilla() -> None:
    assert leer_uso(evento("TransaccionEliminada")) == (USUARIO, UsoEliminado(ESPERADO))


@pytest.mark.parametrize("origen", ["MANUAL", "TICKET", "RECURRENTE", "IMPORTACION"])
def test_otro_origen_no_es_un_uso_y_no_es_un_error(origen: str) -> None:
    """La regla de EventBridge ya filtra por origen; esto es la defensa en profundidad."""
    tx = transaccion(origen=origen)
    if origen == "MANUAL":
        del tx["origenId"]
    assert leer_uso(evento(transaccion=tx)) is None


def test_una_modificacion_no_cambia_los_usos() -> None:
    """`origen` y `origenId` no se editan (ADR 0005): la modificación no cuenta nada."""
    assert leer_uso(evento("TransaccionModificada", transaccion=None)) is None


@pytest.mark.parametrize(
    ("caso", "datos"),
    [
        ("source", {"source": "finanzas.otro"}),
        ("sin detail", {"detail": None}),
        ("versión no aceptada", {"detail": {"version": 2}}),
        ("usuario con #", {"detail": {"usuarioId": "a#b"}}),
        ("usuario vacío", {"detail": {"usuarioId": ""}}),
        ("sin transacción", {"detail": {"transaccion": None}}),
        (
            "sin origenId",
            {
                "detail": {
                    "transaccion": {k: v for k, v in transaccion().items() if k != "origenId"}
                }
            },
        ),
        ("origenId con #", {"detail": {"transaccion": transaccion(origenId="x#y")}}),
        ("versión de la tx", {"detail": {"transaccion": transaccion(version=0)}}),
        ("tipo de evento", {"detail-type": "OtraCosa"}),
    ],
)
def test_lo_que_no_cumple_el_contrato_es_un_evento_no_valido(
    caso: str, datos: dict[str, Any]
) -> None:
    crudo = evento()
    for clave, valor in datos.items():
        if clave == "detail" and isinstance(valor, dict):
            crudo["detail"] = crudo["detail"] | valor
        else:
            crudo[clave] = valor
    with pytest.raises(EventoNoValido):
        leer_uso(crudo)


def test_el_motivo_no_lleva_valores() -> None:
    with pytest.raises(EventoNoValido) as error:
        leer_uso(evento(transaccion=transaccion(origenId="secreto#1")))

    assert "secreto" not in str(error.value)
