"""El traductor público de transacciones: ítem `TX#` del stream → evento de dominio (ADR 0015).

Las imágenes se construyen como las escribe el repositorio (`a_item`) y pasan por el mismo
deserializador que el publicador, así que los números llegan como `Decimal`, igual que en AWS.
La forma de los eventos contra su esquema está en tests/contratos/test_productor_transacciones.py.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from compartido.eventos import TipoDeCambio
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion
from contextos.transacciones.infraestructura.item_transaccion import (
    ItemDeTransaccionCorrupto,
    a_item,
)
from contextos.transacciones.publicacion.traductor import traducir
from tests.unit.transacciones.aplicacion.fabricas import ID, INICIO, USUARIO, datos

PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"


def como_en_el_stream(item: dict[str, Any]) -> dict[str, Any]:
    serializador, deserializador = TypeSerializer(), TypeDeserializer()
    return {k: deserializador.deserialize(serializador.serialize(v)) for k, v in item.items()}


def imagen(transaccion: Transaccion, correlation_id: str | None = "peticion-1") -> dict[str, Any]:
    return como_en_el_stream(a_item(USUARIO, transaccion, correlation_id=correlation_id))


def gasto(**cambios: object) -> Transaccion:
    return Transaccion.registrar(ID, datos(**cambios), INICIO)


def test_insert_es_transaccion_registrada() -> None:
    evento = traducir(TipoDeCambio.INSERT, imagen(gasto(nota="Cena con Ana")), None)

    assert (evento.fuente, evento.nombre, evento.version) == (
        "finanzas.transacciones",
        "TransaccionRegistrada",
        1,
    )
    assert evento.usuario_id == USUARIO
    assert evento.correlation_id == "peticion-1"
    assert evento.ocurrido_en == "2026-12-03T10:00:00Z"
    assert evento.datos == {
        "transaccion": {
            "id": ID,
            "fecha": "2026-12-03",
            "version": 1,
            "tipo": "GASTO",
            "importeCentimos": 1250,
            "moneda": "EUR",
            "categoria": "RESTAURANTES",
            "metodoPago": "TARJETA",
            "naturalezaGasto": "VARIABLE",
            "etiquetas": ["viaje"],
            "origen": "MANUAL",
        }
    }


def test_los_numeros_salen_como_int_y_no_como_decimal() -> None:
    evento = traducir(TipoDeCambio.INSERT, imagen(gasto()), None)
    transaccion = evento.datos["transaccion"]

    assert type(transaccion["importeCentimos"]) is int
    assert type(transaccion["version"]) is int
    assert not any(isinstance(valor, Decimal) for valor in transaccion.values())


def test_la_nota_no_viaja() -> None:
    evento = traducir(TipoDeCambio.INSERT, imagen(gasto(nota="Cena con Ana")), None)

    assert "nota" not in evento.datos["transaccion"]
    assert "Ana" not in repr(evento)


def test_un_ingreso_no_lleva_naturaleza() -> None:
    ingreso = gasto(tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None)

    evento = traducir(TipoDeCambio.INSERT, imagen(ingreso), None)

    assert "naturalezaGasto" not in evento.datos["transaccion"]


def test_desde_una_plantilla_lleva_origen_id() -> None:
    desde_plantilla = Transaccion.registrar(ID, datos(), INICIO, Origen.PLANTILLA, PLANTILLA)

    transaccion = traducir(TipoDeCambio.INSERT, imagen(desde_plantilla), None).datos["transaccion"]

    assert (transaccion["origen"], transaccion["origenId"]) == ("PLANTILLA", PLANTILLA)


def test_modify_es_transaccion_modificada_con_antes_y_despues() -> None:
    original = gasto()
    editada = original.editar(datos(importe_centimos=999), INICIO + timedelta(minutes=5))

    evento = traducir(
        TipoDeCambio.MODIFY, imagen(editada, "peticion-2"), imagen(original, "peticion-1")
    )

    assert evento.nombre == "TransaccionModificada"
    assert evento.datos["antes"]["importeCentimos"] == 1250
    assert evento.datos["antes"]["version"] == 1
    assert evento.datos["despues"]["importeCentimos"] == 999
    assert evento.datos["despues"]["version"] == 2
    # La petición y la hora son las de la escritura nueva.
    assert evento.correlation_id == "peticion-2"
    assert evento.ocurrido_en == "2026-12-03T10:05:00Z"


def test_remove_es_transaccion_eliminada_sin_hora_propia() -> None:
    evento = traducir(TipoDeCambio.REMOVE, None, imagen(gasto()))

    assert evento.nombre == "TransaccionEliminada"
    assert evento.datos["transaccion"]["id"] == ID
    # El borrado no escribe nada: la hora la pone el publicador (la del registro del stream).
    assert evento.ocurrido_en is None
    # ADR 0015: el correlationId de un borrado es el de la última escritura.
    assert evento.correlation_id == "peticion-1"


def test_sin_correlation_id_lo_deja_al_publicador() -> None:
    evento = traducir(TipoDeCambio.INSERT, imagen(gasto(), correlation_id=None), None)

    assert evento.correlation_id is None


# --- Ítems que no se pueden traducir -----------------------------------------------------


@pytest.mark.parametrize(
    ("tipo", "nueva", "vieja"),
    [
        pytest.param(TipoDeCambio.INSERT, None, None, id="insert-sin-imagen-nueva"),
        pytest.param(TipoDeCambio.REMOVE, None, None, id="remove-sin-imagen-vieja"),
        pytest.param(TipoDeCambio.MODIFY, "valida", None, id="modify-sin-imagen-vieja"),
    ],
)
def test_falta_una_imagen(tipo: TipoDeCambio, nueva: object, vieja: object) -> None:
    valida = imagen(gasto())

    with pytest.raises(ItemDeTransaccionCorrupto):
        traducir(tipo, valida if nueva else None, valida if vieja else None)


@pytest.mark.parametrize(
    "cambio",
    [
        pytest.param({"importeCentimos": Decimal("12.5")}, id="importe-con-decimales"),
        pytest.param({"schemaVersion": Decimal(99)}, id="version-futura"),
        pytest.param({"PK": "SISTEMA"}, id="pk-sin-usuario"),
        pytest.param({"PK": "USER#"}, id="pk-con-usuario-vacio"),
        pytest.param({"SK": "TX#2026-12-04#otro"}, id="sk-incoherente"),
        pytest.param({"categoria": "INVENTADA"}, id="categoria-desconocida"),
    ],
)
def test_un_item_corrupto_es_un_error(cambio: dict[str, Any]) -> None:
    with pytest.raises(ItemDeTransaccionCorrupto):
        traducir(TipoDeCambio.INSERT, imagen(gasto()) | cambio, None)


def test_un_modify_no_puede_cambiar_la_fecha() -> None:
    """La fecha está en la SK: si cambia, llega como REMOVE + INSERT (ADR 0002)."""
    original = gasto()
    otra_fecha = original.editar(datos(fecha="2026-12-04"), INICIO + timedelta(minutes=1))

    with pytest.raises(ItemDeTransaccionCorrupto):
        traducir(TipoDeCambio.MODIFY, imagen(otra_fecha), imagen(original))
