"""Test de contrato del productor: lo que publica el publicador con el traductor de transacciones
cumple los esquemas de contratos/eventos/ (ADR 0015).

Se usa el código real de punta a punta (ítem del repositorio → traductor → envoltura del
publicador), así que un cambio en cualquiera de los tres que rompa el contrato falla aquí.
"""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from compartido.eventos import TipoDeCambio
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.item_transaccion import a_item
from contextos.transacciones.publicacion.traductor import traducir
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem
from plataforma.publicador.aplicacion.evento_de_dominio import componer
from tests.unit.transacciones.aplicacion.fabricas import ID, INICIO, USUARIO, datos

Errores = Callable[[str, Any], list[str]]

PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"


def imagen(transaccion: Transaccion, correlation_id: str | None) -> dict[str, Any]:
    serializador, deserializador = TypeSerializer(), TypeDeserializer()
    item = a_item(USUARIO, transaccion, correlation_id=correlation_id)
    return {k: deserializador.deserialize(serializador.serialize(v)) for k, v in item.items()}


def publicado(
    tipo: TipoDeCambio, nueva: dict[str, Any] | None, vieja: dict[str, Any] | None
) -> dict[str, Any]:
    """El evento como lo entregaría EventBridge a un consumidor."""
    cambio = CambioDeItem(
        "c4ca4238a0b923820dcc509a6f75849b", "00001", tipo, nueva, vieja, "2026-12-03T10:07:00Z"
    )
    evento = componer(cambio, traducir(tipo, nueva, vieja))
    return {"source": evento.fuente, "detail-type": evento.nombre, "detail": evento.detalle}


GASTO = Transaccion.registrar(ID, datos(nota="Cena con Ana"), INICIO)
INGRESO = Transaccion.registrar(
    ID, datos(tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None), INICIO
)
DESDE_PLANTILLA = Transaccion.registrar(ID, datos(), INICIO, Origen.PLANTILLA, PLANTILLA)
RECURRENTE = Transaccion.registrar(
    "REC-abc123-2026-12", datos(etiquetas=[]), INICIO, Origen.RECURRENTE, "abc123"
)


@pytest.mark.parametrize(
    "transaccion",
    [
        pytest.param(GASTO, id="gasto-con-nota"),
        pytest.param(INGRESO, id="ingreso"),
        pytest.param(DESDE_PLANTILLA, id="desde-plantilla"),
        pytest.param(RECURRENTE, id="recurrente"),
    ],
)
@pytest.mark.parametrize("correlation_id", ["JZ3K6hgYIAMEJ8g=", None])
def test_registrada_cumple_el_contrato(
    errores_de_evento: Errores, transaccion: Transaccion, correlation_id: str | None
) -> None:
    evento = publicado(TipoDeCambio.INSERT, imagen(transaccion, correlation_id), None)

    assert errores_de_evento("TransaccionRegistrada.v1", evento) == []


def test_modificada_cumple_el_contrato(errores_de_evento: Errores) -> None:
    editada = GASTO.editar(datos(importe_centimos=999, nota=None), INICIO + timedelta(minutes=3))

    evento = publicado(
        TipoDeCambio.MODIFY, imagen(editada, "peticion-2"), imagen(GASTO, "peticion-1")
    )

    assert errores_de_evento("TransaccionModificada.v1", evento) == []


def test_eliminada_cumple_el_contrato(errores_de_evento: Errores) -> None:
    evento = publicado(TipoDeCambio.REMOVE, None, imagen(DESDE_PLANTILLA, "peticion-1"))

    assert errores_de_evento("TransaccionEliminada.v1", evento) == []
    assert evento["detail"]["ocurridoEn"] == "2026-12-03T10:07:00Z"


def test_el_contrato_rechazaria_la_nota_si_el_traductor_la_dejara_pasar(
    errores_de_evento: Errores,
) -> None:
    """Prueba que este test puede fallar: si el traductor publicara la nota, el esquema lo vería."""
    evento = publicado(TipoDeCambio.INSERT, imagen(GASTO, None), None)
    evento["detail"]["transaccion"]["nota"] = "Cena con Ana"

    assert errores_de_evento("TransaccionRegistrada.v1", evento) != []
