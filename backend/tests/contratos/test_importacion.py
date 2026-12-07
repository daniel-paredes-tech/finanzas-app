"""Contrato de punta a punta de `TransaccionSolicitada` (ADR 0005, 0015 y 0020).

- Productor: lo que guarda el outbox de importacion (`SOLICITUDTX#`), traducido por su traductor
  y con la envoltura del publicador, cumple el esquema.
- Consumidor: eso mismo lo acepta el lector de transacciones, y la transacción que sale es la
  pedida. Si cualquiera de los dos lados cambia, este test lo ve.
"""

from collections.abc import Callable
from datetime import date
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from compartido.eventos import TipoDeCambio
from contextos.importacion.dominio.extracto import FilaDelExtracto
from contextos.importacion.dominio.solicitud import solicitud_de
from contextos.importacion.infraestructura.repositorio_solicitudes_dynamodb import (
    PREFIJO,
    TIPO_ENTIDAD,
    solicitud_a_evento,
)
from contextos.importacion.publicacion.traductor import traducir
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.entrada.evento_solicitud import leer_solicitud
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem
from plataforma.publicador.aplicacion.evento_de_dominio import componer
from plataforma.publicador.entrada.dependencias import TRADUCTORES

Errores = Callable[[str, Any], list[str]]
USUARIO = "a1b2c3d4-0000-7000-8000-000000000001"
IMPORTACION = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
ID_TX = "IMP-" + "0f" * 32

GASTO = FilaDelExtracto(2, date(2026, 11, 28), -2340, "SÚPER «EL SOL»", "RESTAURANTES")
INGRESO = FilaDelExtracto(3, date(2026, 11, 30), 185000, "NÓMINA", "NOMINA")


def _imagen(fila: FilaDelExtracto) -> dict[str, Any]:
    """El ítem como lo escribe el adaptador y como lo entrega el stream (números en Decimal)."""
    item = {
        "PK": f"USER#{USUARIO}",
        "SK": f"{PREFIJO}{ID_TX}",
        "tipoEntidad": TIPO_ENTIDAD,
        "schemaVersion": 1,
        "idImportacion": IMPORTACION,
        "correlationId": IMPORTACION,
        "creadaEn": "2026-12-07T10:00:00Z",
        "solicitud": solicitud_a_evento(solicitud_de(fila, ID_TX, IMPORTACION)),
    }
    serializador, deserializador = TypeSerializer(), TypeDeserializer()
    return {k: deserializador.deserialize(serializador.serialize(v)) for k, v in item.items()}


def _publicado(fila: FilaDelExtracto) -> dict[str, Any]:
    cambio = CambioDeItem(
        "e-1", "00001", TipoDeCambio.INSERT, _imagen(fila), None, "2026-12-07T10:00:01Z"
    )
    traducido = traducir(cambio.tipo, cambio.nueva, cambio.vieja)
    assert traducido is not None
    evento = componer(cambio, traducido)
    return {"source": evento.fuente, "detail-type": evento.nombre, "detail": evento.detalle}


def test_el_publicador_tiene_el_traductor_de_las_solicitudes() -> None:
    assert TRADUCTORES[TIPO_ENTIDAD] is traducir


@pytest.mark.parametrize("fila", [GASTO, INGRESO], ids=["gasto", "ingreso"])
def test_el_evento_publicado_cumple_el_contrato(
    errores_de_evento: Errores, fila: FilaDelExtracto
) -> None:
    assert errores_de_evento("TransaccionSolicitada.v1", _publicado(fila)) == []


@pytest.mark.parametrize("fila", [GASTO, INGRESO], ids=["gasto", "ingreso"])
def test_transacciones_acepta_lo_que_pide_importacion(fila: FilaDelExtracto) -> None:
    leida = leer_solicitud(_publicado(fila))

    assert (leida.usuario_id, leida.id, leida.origen, leida.origen_id) == (
        USUARIO,
        ID_TX,
        Origen.IMPORTACION,
        IMPORTACION,
    )
    assert leida.datos.fecha == fila.fecha
    assert leida.datos.importe.centimos == abs(fila.importe_centimos)
    assert leida.datos.categoria.value == fila.categoria
    assert leida.datos.nota == fila.concepto
    assert leida.correlation_id == IMPORTACION


@pytest.mark.parametrize("tipo", [TipoDeCambio.MODIFY, TipoDeCambio.REMOVE])
def test_solo_el_alta_produce_el_evento(tipo: TipoDeCambio) -> None:
    imagen = _imagen(GASTO)
    assert traducir(tipo, imagen, imagen) is None
