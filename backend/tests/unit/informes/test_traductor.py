"""El traductor público de informes: ítem `SUMMARY#` del stream → ResumenMensualRecalculado."""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from compartido.eventos import TipoDeCambio
from contextos.informes.aplicacion.repositorio_resumenes import ResumenGuardado
from contextos.informes.dominio.movimiento import TipoMovimiento
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.infraestructura.item_resumen import ResumenCorrupto, a_item
from contextos.informes.publicacion.traductor import traducir
from tests.unit.informes.falsos import AHORA, DICIEMBRE, USUARIO, movimiento


def imagen(guardado: ResumenGuardado, correlation_id: str | None = "c-1") -> dict[str, Any]:
    serializador, deserializador = TypeSerializer(), TypeDeserializer()
    item = a_item(USUARIO, guardado, correlation_id)
    return {k: deserializador.deserialize(serializador.serialize(v)) for k, v in item.items()}


RESUMEN = ResumenMensual.calcular(
    DICIEMBRE,
    [
        movimiento("a", tipo=TipoMovimiento.INGRESO, importe_centimos=3, categoria="NOMINA"),
        movimiento("b", importe_centimos=2),
    ],
)
GUARDADO = ResumenGuardado(RESUMEN, 4, AHORA, AHORA + timedelta(minutes=5))


@pytest.mark.parametrize("tipo", [TipoDeCambio.INSERT, TipoDeCambio.MODIFY])
def test_insert_o_modify_es_resumen_recalculado(tipo: TipoDeCambio) -> None:
    evento = traducir(tipo, imagen(GUARDADO), None)

    assert evento is not None
    assert (evento.fuente, evento.nombre, evento.version) == (
        "finanzas.informes",
        "ResumenMensualRecalculado",
        1,
    )
    assert evento.usuario_id == USUARIO
    assert evento.correlation_id == "c-1"
    assert evento.ocurrido_en == "2026-12-03T10:05:00Z"
    assert evento.datos == {
        "resumen": {
            "mes": "2026-12",
            "version": 4,
            "ingresos": 3,
            "gastos": 2,
            "fijos": 0,
            "variables": 2,
            "porCategoria": {"NOMINA": 3, "RESTAURANTES": 2},
            "porMetodoPago": {"TARJETA": 2},
            "tasaAhorroPuntosBasicos": 3333,
            "numTransacciones": 2,
        }
    }
    assert not any(isinstance(v, Decimal) for v in evento.datos["resumen"].values())


def test_un_remove_no_produce_evento() -> None:
    assert traducir(TipoDeCambio.REMOVE, None, imagen(GUARDADO)) is None


def test_sin_ingresos_la_tasa_es_null() -> None:
    vacio = ResumenGuardado(ResumenMensual(DICIEMBRE), 1, AHORA, AHORA)

    evento = traducir(TipoDeCambio.INSERT, imagen(vacio, None), None)

    assert evento is not None
    assert evento.datos["resumen"]["tasaAhorroPuntosBasicos"] is None
    assert evento.correlation_id is None


@pytest.mark.parametrize(
    ("tipo", "nueva"),
    [
        pytest.param(TipoDeCambio.INSERT, None, id="sin-imagen"),
        pytest.param(TipoDeCambio.INSERT, {"PK": "SISTEMA"}, id="pk-sin-usuario"),
        pytest.param(TipoDeCambio.MODIFY, {"ingresos": Decimal("1.5")}, id="corrupto"),
    ],
)
def test_lo_que_no_se_puede_traducir(tipo: TipoDeCambio, nueva: dict[str, Any] | None) -> None:
    with pytest.raises(ResumenCorrupto):
        traducir(tipo, None if nueva is None else imagen(GUARDADO) | nueva, None)
