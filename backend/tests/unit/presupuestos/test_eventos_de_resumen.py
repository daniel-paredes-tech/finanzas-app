"""Tests del lector de `ResumenMensualRecalculado` en el borde de alertas-presupuesto."""

from typing import Any

import pytest

from compartido.mes import Mes
from contextos.presupuestos.entrada.eventos_de_resumen import EventoNoValido, leer_resumen

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"


def evento(**cambios_detalle: Any) -> dict[str, Any]:
    detalle: dict[str, Any] = {
        "version": 1,
        "idEvento": "e-1",
        "ocurridoEn": "2026-12-08T10:00:00Z",
        "correlationId": "c-1",
        "usuarioId": USUARIO,
        "resumen": {"mes": "2026-12", "porCategoria": {"OCIO": 21000, "NOMINA": 180000}},
    }
    return {
        "source": "finanzas.informes",
        "detail-type": "ResumenMensualRecalculado",
        "detail": detalle | cambios_detalle,
    }


def test_lee_el_usuario_el_mes_y_lo_gastado() -> None:
    usuario, resumen = leer_resumen(evento())

    assert usuario == USUARIO
    assert resumen.mes == Mes(2026, 12)
    assert resumen.gastado_por_categoria == {"OCIO": 21000, "NOMINA": 180000}


@pytest.mark.parametrize(
    "malo",
    [
        evento() | {"source": "finanzas.transacciones"},
        evento() | {"detail-type": "TransaccionRegistrada"},
        evento() | {"detail": None},
        evento(version=2),
        evento(version=True),
        evento(usuarioId="USER#x"),
        evento(usuarioId=None),
        evento(resumen=None),
        evento(resumen={"mes": "2026-13", "porCategoria": {}}),
        evento(resumen={"mes": "2026-12"}),
        evento(resumen={"mes": "2026-12", "porCategoria": {"OCIO": 0}}),
        evento(resumen={"mes": "2026-12", "porCategoria": {"OCIO": 1.5}}),
        evento(resumen={"mes": "2026-12", "porCategoria": {"OCIO": True}}),
        evento(resumen={"mes": "2026-12", "porCategoria": {"ocio#x": 1}}),
    ],
)
def test_rechaza_lo_que_no_cumple_el_contrato(malo: dict[str, Any]) -> None:
    with pytest.raises(EventoNoValido) as error:
        leer_resumen(malo)

    assert "21000" not in str(error.value) and USUARIO not in str(error.value)
