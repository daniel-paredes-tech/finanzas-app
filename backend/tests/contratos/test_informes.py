"""Contratos de informes (ADR 0015 y 0017).

- Productor: el `ResumenMensualRecalculado` que sale del traductor de informes y la envoltura
  del publicador cumple su esquema.
- Consumidor: lo que produce el traductor de **transacciones** (que ya cumple su esquema, ver
  test_productor_transacciones.py) lo acepta la validación de informes en el borde. Si alguno
  de los dos lados cambia, este test lo ve.
"""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from compartido.eventos import TipoDeCambio
from contextos.informes.aplicacion.cambio_de_transaccion import Eliminada, Modificada, Registrada
from contextos.informes.aplicacion.repositorio_resumenes import ResumenGuardado
from contextos.informes.dominio.movimiento import TipoMovimiento
from contextos.informes.dominio.resumen_mensual import ResumenMensual
from contextos.informes.entrada.eventos_de_transaccion import leer_cambio
from contextos.informes.infraestructura import item_resumen
from contextos.informes.publicacion.traductor import traducir as traducir_resumen
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura import item_transaccion
from contextos.transacciones.publicacion.traductor import traducir as traducir_transaccion
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem
from plataforma.publicador.aplicacion.evento_de_dominio import componer
from tests.unit.informes.falsos import AHORA, DICIEMBRE, USUARIO, movimiento
from tests.unit.transacciones.aplicacion.fabricas import ID, INICIO, datos

Errores = Callable[[str, Any], list[str]]


def _como_en_el_stream(item: dict[str, Any]) -> dict[str, Any]:
    serializador, deserializador = TypeSerializer(), TypeDeserializer()
    return {k: deserializador.deserialize(serializador.serialize(v)) for k, v in item.items()}


def _publicado(
    traductor: Any, tipo: TipoDeCambio, nueva: dict[str, Any] | None, vieja: dict[str, Any] | None
) -> dict[str, Any]:
    cambio = CambioDeItem("e-1", "00001", tipo, nueva, vieja, "2026-12-03T10:07:00Z")
    evento = componer(cambio, traductor(tipo, nueva, vieja))
    return {"source": evento.fuente, "detail-type": evento.nombre, "detail": evento.detalle}


# --- Productor: ResumenMensualRecalculado ------------------------------------------------


@pytest.mark.parametrize(
    "resumen",
    [
        pytest.param(ResumenMensual(DICIEMBRE), id="mes-en-ceros"),
        pytest.param(
            ResumenMensual.calcular(
                DICIEMBRE,
                [
                    movimiento("a", tipo=TipoMovimiento.INGRESO, categoria="NOMINA"),
                    movimiento("b", importe_centimos=100000000),
                    movimiento("c", importe_centimos=100000000),
                ],
            ),
            id="gasta-mas-de-lo-que-ingresa",
        ),
    ],
)
@pytest.mark.parametrize("correlation_id", ["c-1", None])
def test_resumen_recalculado_cumple_el_contrato(
    errores_de_evento: Errores, resumen: ResumenMensual, correlation_id: str | None
) -> None:
    guardado = ResumenGuardado(resumen, 2, AHORA, AHORA + timedelta(minutes=1))
    nueva = _como_en_el_stream(item_resumen.a_item(USUARIO, guardado, correlation_id))

    evento = _publicado(traducir_resumen, TipoDeCambio.MODIFY, nueva, None)

    assert errores_de_evento("ResumenMensualRecalculado.v1", evento) == []


# --- Consumidor: informes acepta lo que publica transacciones ----------------------------

GASTO = Transaccion.registrar(ID, datos(nota="Cena"), INICIO)
INGRESO = Transaccion.registrar(
    ID, datos(tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None), INICIO
)
DESDE_PLANTILLA = Transaccion.registrar(
    ID, datos(), INICIO, Origen.PLANTILLA, "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
)


def _imagen_tx(transaccion: Transaccion) -> dict[str, Any]:
    return _como_en_el_stream(item_transaccion.a_item(USUARIO, transaccion, correlation_id="c"))


@pytest.mark.parametrize("transaccion", [GASTO, INGRESO, DESDE_PLANTILLA])
def test_informes_acepta_cada_evento_de_transaccion(
    errores_de_evento: Errores, transaccion: Transaccion
) -> None:
    editada = transaccion.editar(transaccion.datos, INICIO + timedelta(minutes=1))
    casos = [
        (TipoDeCambio.INSERT, _imagen_tx(transaccion), None, Registrada),
        (TipoDeCambio.MODIFY, _imagen_tx(editada), _imagen_tx(transaccion), Modificada),
        (TipoDeCambio.REMOVE, None, _imagen_tx(editada), Eliminada),
    ]
    for tipo, nueva, vieja, esperado in casos:
        evento = _publicado(traducir_transaccion, tipo, nueva, vieja)
        assert errores_de_evento(f"{evento['detail-type']}.v1", evento) == []

        usuario, cambio = leer_cambio(evento)

        assert usuario == USUARIO
        assert isinstance(cambio, esperado)


def test_el_movimiento_que_ve_informes_es_el_de_la_transaccion() -> None:
    evento = _publicado(traducir_transaccion, TipoDeCambio.INSERT, _imagen_tx(GASTO), None)

    _, cambio = leer_cambio(evento)

    assert isinstance(cambio, Registrada)
    movimiento_ = cambio.transaccion.movimiento
    assert (movimiento_.id, movimiento_.fecha, movimiento_.version) == (ID, GASTO.fecha, 1)
    assert movimiento_.importe_centimos == GASTO.datos.importe.centimos
    assert movimiento_.categoria == GASTO.datos.categoria.value
    assert cambio.transaccion.etiquetas == GASTO.datos.etiquetas
