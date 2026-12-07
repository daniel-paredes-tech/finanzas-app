"""Contrato del consumidor de plantillas (ADR 0018): lo que produce el traductor de
**transacciones** (que ya cumple su esquema, test_productor_transacciones.py) lo acepta el lector
de eventos del contador de usos. Si alguno de los dos lados cambia, este test lo ve.
"""

from typing import Any

from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from compartido.eventos import TipoDeCambio
from contextos.plantillas.aplicacion.actualizar_usos_de_plantilla import UsoEliminado, UsoRegistrado
from contextos.plantillas.entrada.eventos_de_uso import leer_uso
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura import item_transaccion
from contextos.transacciones.publicacion.traductor import traducir
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem
from plataforma.publicador.aplicacion.evento_de_dominio import componer
from tests.unit.transacciones.aplicacion.fabricas import ID, INICIO, datos

USUARIO = "a1b2c3d4-0000-7000-8000-000000000001"
PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
DESDE_PLANTILLA = Transaccion.registrar(ID, datos(), INICIO, Origen.PLANTILLA, PLANTILLA)
MANUAL = Transaccion.registrar(ID, datos(), INICIO)


def _imagen(transaccion: Transaccion) -> dict[str, Any]:
    item = item_transaccion.a_item(USUARIO, transaccion, correlation_id="c")
    serializador, deserializador = TypeSerializer(), TypeDeserializer()
    return {k: deserializador.deserialize(serializador.serialize(v)) for k, v in item.items()}


def _publicado(tipo: TipoDeCambio, nueva: Any, vieja: Any) -> dict[str, Any]:
    cambio = CambioDeItem("e-1", "00001", tipo, nueva, vieja, "2026-12-03T10:07:00Z")
    evento = componer(cambio, traducir(tipo, nueva, vieja))
    return {"source": evento.fuente, "detail-type": evento.nombre, "detail": evento.detalle}


def test_acepta_el_alta_desde_una_plantilla() -> None:
    leido = leer_uso(_publicado(TipoDeCambio.INSERT, _imagen(DESDE_PLANTILLA), None))

    assert leido is not None
    usuario, cambio = leido
    assert usuario == USUARIO
    assert isinstance(cambio, UsoRegistrado)
    assert (cambio.uso.id_plantilla, cambio.uso.id_transaccion, cambio.uso.version_tx) == (
        PLANTILLA,
        ID,
        1,
    )


def test_acepta_el_borrado_de_una_transaccion_de_plantilla() -> None:
    leido = leer_uso(_publicado(TipoDeCambio.REMOVE, None, _imagen(DESDE_PLANTILLA)))

    assert leido is not None and isinstance(leido[1], UsoEliminado)


def test_una_transaccion_manual_no_es_un_uso() -> None:
    assert leer_uso(_publicado(TipoDeCambio.INSERT, _imagen(MANUAL), None)) is None
