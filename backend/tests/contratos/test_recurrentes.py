"""Contrato productor y consumidor de la solicitud de recurrentes (ADR 0005 y 0023).

- Productor: la marca del mes (`MODIFY` de un `REC#` que cambia `ultimoMesGenerado`), pasada
  por el traductor que el publicador tiene registrado para `Recurrente`, cumple
  `TransaccionSolicitada.v1`.
- Consumidor: el lector de transacciones la acepta, con `origen = RECURRENTE` y el ID
  determinista. Si alguno de los dos lados cambia, este test lo ve.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from typing import Any

import pytest
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from compartido.eventos import TipoDeCambio
from compartido.mes import Mes
from contextos.recurrentes.dominio.recurrente import Recurrente
from contextos.recurrentes.infraestructura import item_recurrente
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.entrada.evento_solicitud import leer_solicitud
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem
from plataforma.publicador.aplicacion.evento_de_dominio import componer
from plataforma.publicador.entrada.dependencias import TRADUCTORES
from tests.unit.recurrentes.fabricas import ID, INICIO, USUARIO, datos

Errores = Callable[[str, Any], list[str]]

ALQUILER = Recurrente.crear(ID, datos(dia_del_mes=31), INICIO)
NOMINA = Recurrente.crear(
    ID, datos(tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None, nombre="Nómina"), INICIO
)


def generado(recurrente: Recurrente, mes: Mes, fecha: date) -> Recurrente:
    return replace(
        recurrente,
        ultimo_mes_generado=mes,
        ultima_fecha_generada=fecha,
        version=recurrente.version + 1,
    )


def imagen(recurrente: Recurrente, correlation_id: str | None = None) -> dict[str, Any]:
    item = item_recurrente.a_item(USUARIO, recurrente)
    if correlation_id:
        item["correlationId"] = correlation_id
    serializador, deserializador = TypeSerializer(), TypeDeserializer()
    return {k: deserializador.deserialize(serializador.serialize(v)) for k, v in item.items()}


def publicado(nueva: Recurrente, vieja: Recurrente) -> dict[str, Any] | None:
    cambio = CambioDeItem(
        "e-1",
        "00001",
        TipoDeCambio.MODIFY,
        imagen(nueva, "c-rec"),
        imagen(vieja),
        "2026-11-30T05:00:01Z",
    )
    traducido = TRADUCTORES["Recurrente"](TipoDeCambio.MODIFY, cambio.nueva, cambio.vieja)
    if traducido is None:
        return None
    evento = componer(cambio, traducido)
    return {"source": evento.fuente, "detail-type": evento.nombre, "detail": evento.detalle}


@pytest.mark.parametrize(
    ("recurrente", "mes", "fecha"),
    [
        (ALQUILER, Mes(2026, 11), date(2026, 11, 30)),  # un 31 en noviembre
        (NOMINA, Mes(2026, 12), date(2026, 12, 1)),
    ],
)
def test_la_marca_publica_una_solicitud_valida_que_transacciones_acepta(
    errores_de_evento: Errores, recurrente: Recurrente, mes: Mes, fecha: date
) -> None:
    evento = publicado(generado(recurrente, mes, fecha), recurrente)

    assert evento is not None
    assert errores_de_evento("TransaccionSolicitada.v1", evento) == []
    leida = leer_solicitud(evento)
    assert (leida.usuario_id, leida.id, leida.origen, leida.origen_id) == (
        USUARIO,
        f"REC-{ID}-{mes}",
        Origen.RECURRENTE,
        ID,
    )
    assert leida.datos.fecha == fecha
    assert leida.correlation_id == "c-rec"


def test_el_mes_siguiente_publica_otra_con_otro_id() -> None:
    diciembre = generado(ALQUILER, Mes(2026, 12), date(2026, 12, 31))
    enero = generado(diciembre, Mes(2027, 1), date(2027, 1, 31))

    evento = publicado(enero, diciembre)

    assert evento is not None
    assert evento["detail"]["solicitud"]["id"] == f"REC-{ID}-2027-01"


def test_editar_conservando_la_marca_no_publica_nada() -> None:
    marcado = generado(ALQUILER, Mes(2026, 12), date(2026, 12, 31))
    editado = marcado.editar(datos(dia_del_mes=5), INICIO)

    assert publicado(editado, marcado) is None
    assert publicado(ALQUILER.editar(datos(dia_del_mes=5), INICIO), ALQUILER) is None
