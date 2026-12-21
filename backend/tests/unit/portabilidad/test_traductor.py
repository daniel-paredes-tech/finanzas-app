"""El traductor del outbox de portabilidad (plan 10; ADR 0015 y 0036).

`contextos.portabilidad.publicacion.traductor.traducir(tipo, nueva, vieja)` (la misma firma que los
demás traductores), registrado en el publicador para tres `tipoEntidad`:
- `Exportacion`: solo el INSERT -> `ExportacionSolicitada` (solo ids).
- `ImportacionCompleta`: solo el MODIFY con estado viejo BORRADOR y nuevo CONFIRMADA ->
  `ImportacionConfirmada` (solo ids). Los demás MODIFY (resultados mientras está CONFIRMADA, el paso
  a COMPLETADA...) no publican nada.
- `SolicitudTransaccionPortabilidad`: solo el INSERT -> `TransaccionSolicitada` con
  `fuente = finanzas.portabilidad` y la solicitud tal como se guardó (con su nota).
Todo lo demás devuelve `None`. Un ítem corrupto lanza un error sin valores de la persona.
"""

from typing import Any

import pytest

from compartido.eventos import TipoDeCambio
from tests.unit.portabilidad.fabricas import ID, OTRO_ID, PARTES, USUARIO, modulo

SOL = {
    "id": "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f",
    "fecha": "2026-11-28",
    "tipo": "GASTO",
    "importeCentimos": 1250,
    "moneda": "EUR",
    "categoria": "OTROS_GASTOS",
    "metodoPago": "TARJETA",
    "naturalezaGasto": "VARIABLE",
    "etiquetas": ["viaje"],
    "origen": "MANUAL",
    "nota": "SECRETO-731",
}


def traducir(tipo: TipoDeCambio, nueva: Any, vieja: Any) -> Any:
    return modulo("contextos.portabilidad.publicacion.traductor").traducir(tipo, nueva, vieja)


def base(sk: str, tipo: str, **campos: Any) -> dict[str, Any]:
    return {
        "PK": f"USER#{USUARIO}",
        "SK": sk,
        "tipoEntidad": tipo,
        "schemaVersion": 1,
        "correlationId": "corr-1",
        "creadoEn": "2026-12-20T10:00:00Z",
        "actualizadoEn": "2026-12-20T10:00:00Z",
    } | campos


def exportacion(**campos: Any) -> dict[str, Any]:
    return (
        base(
            f"EXPORT#{ID}",
            "Exportacion",
            id=ID,
            formatVersion=1,
            partesEsperadas=list(PARTES),
        )
        | {"estado": "PREPARANDO"}
        | campos
    )


def importacion(estado: str, **campos: Any) -> dict[str, Any]:
    resumen = {
        "formatVersion": 1,
        "exportadoEn": "2026-12-20T09:00:00Z",
        "recuento": {"transacciones": 1, "plantillas": 0, "presupuestos": 0, "recurrentes": 0},
        "primeraFecha": "2026-11-28",
        "ultimaFecha": "2026-11-28",
    }
    return (
        base(f"IMPORTCOMPLETA#{ID}", "ImportacionCompleta", id=ID, estado=estado, resumen=resumen)
        | campos
    )


def solicitud(**campos: Any) -> dict[str, Any]:
    return base(
        f"PORTSOLTX#{SOL['id']}",
        "SolicitudTransaccionPortabilidad",
        idImportacion=ID,
        solicitud=dict(SOL),
        **campos,
    )


# --- Exportacion ------------------------------------------------------------------------------


def test_el_insert_de_una_exportacion_publica_exportacion_solicitada_con_solo_ids() -> None:
    evento = traducir(TipoDeCambio.INSERT, exportacion(), None)

    assert evento.fuente == "finanzas.portabilidad"
    assert evento.nombre == "ExportacionSolicitada"
    assert evento.version == 1
    assert evento.usuario_id == USUARIO
    assert evento.correlation_id == "corr-1"
    exportada = evento.datos["exportacion"]
    assert exportada["id"] == ID and exportada["formatVersion"] == 1
    assert sorted(exportada["partes"]) == sorted(PARTES)
    assert set(evento.datos) == {"exportacion"}


@pytest.mark.parametrize("tipo", [TipoDeCambio.MODIFY, TipoDeCambio.REMOVE])
def test_el_modify_y_el_remove_de_una_exportacion_no_publican(tipo: TipoDeCambio) -> None:
    nueva = exportacion(estado="LISTA") if tipo is TipoDeCambio.MODIFY else None
    assert traducir(tipo, nueva, exportacion()) is None


def test_una_exportacion_sin_su_id_falla_sin_valores() -> None:
    with pytest.raises(ValueError) as error:
        traducir(TipoDeCambio.INSERT, exportacion() | {"id": 5}, None)

    assert USUARIO not in str(error.value)


# --- ImportacionCompleta ----------------------------------------------------------------------


def test_borrador_a_confirmada_publica_importacion_confirmada_con_solo_ids() -> None:
    evento = traducir(TipoDeCambio.MODIFY, importacion("CONFIRMADA"), importacion("BORRADOR"))

    assert evento.fuente == "finanzas.portabilidad"
    assert evento.nombre == "ImportacionConfirmada"
    assert evento.usuario_id == USUARIO
    confirmada = evento.datos["importacion"]
    assert confirmada["id"] == ID and confirmada["formatVersion"] == 1
    assert sorted(confirmada["partes"]) == sorted(PARTES)
    assert set(evento.datos) == {"importacion"}


@pytest.mark.parametrize(
    ("nueva", "vieja"),
    [
        ("VALIDANDO", "ESPERANDO_ARCHIVO"),
        ("BORRADOR", "VALIDANDO"),
        ("RECHAZADA", "VALIDANDO"),
        ("CONFIRMADA", "CONFIRMADA"),  # un resultado mientras está confirmada
        ("COMPLETADA", "CONFIRMADA"),
        ("CONFIRMADA", "VALIDANDO"),  # no puede pasar, pero no es BORRADOR
    ],
)
def test_cualquier_otro_modify_de_una_importacion_no_publica(nueva: str, vieja: str) -> None:
    assert traducir(TipoDeCambio.MODIFY, importacion(nueva), importacion(vieja)) is None


@pytest.mark.parametrize("tipo", [TipoDeCambio.INSERT, TipoDeCambio.REMOVE])
def test_el_insert_y_el_remove_de_una_importacion_no_publican(tipo: TipoDeCambio) -> None:
    nueva = importacion("ESPERANDO_ARCHIVO") if tipo is TipoDeCambio.INSERT else None
    vieja = importacion("BORRADOR") if tipo is TipoDeCambio.REMOVE else None

    assert traducir(tipo, nueva, vieja) is None


def test_un_modify_sin_las_dos_imagenes_falla() -> None:
    with pytest.raises(ValueError):
        traducir(TipoDeCambio.MODIFY, importacion("CONFIRMADA"), None)


# --- SolicitudTransaccionPortabilidad ---------------------------------------------------------


def test_el_insert_de_una_solicitud_publica_transaccion_solicitada_de_portabilidad() -> None:
    evento = traducir(TipoDeCambio.INSERT, solicitud(), None)

    assert evento.fuente == "finanzas.portabilidad"
    assert evento.nombre == "TransaccionSolicitada"
    assert evento.version == 1
    assert evento.usuario_id == USUARIO
    assert evento.datos == {"solicitud": SOL}  # con su nota: lo guardó así, como en importacion


def test_los_numeros_del_stream_llegan_como_enteros() -> None:
    from decimal import Decimal

    item = solicitud()
    item["solicitud"] = dict(SOL) | {"importeCentimos": Decimal("1250")}

    evento = traducir(TipoDeCambio.INSERT, item, None)

    assert evento.datos["solicitud"]["importeCentimos"] == 1250
    assert isinstance(evento.datos["solicitud"]["importeCentimos"], int)


@pytest.mark.parametrize("tipo", [TipoDeCambio.MODIFY, TipoDeCambio.REMOVE])
def test_el_modify_y_el_remove_de_una_solicitud_no_publican(tipo: TipoDeCambio) -> None:
    assert traducir(tipo, solicitud() if tipo is TipoDeCambio.MODIFY else None, solicitud()) is None


def test_una_solicitud_sin_la_forma_esperada_falla_sin_valores() -> None:
    corrupta = solicitud() | {"solicitud": "no es un objeto"}

    with pytest.raises(ValueError) as error:
        traducir(TipoDeCambio.INSERT, corrupta, None)

    assert "SECRETO" not in str(error.value) and USUARIO not in str(error.value)


# --- Todos ------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "item",
    [
        exportacion() | {"PK": "USER#"},
        exportacion() | {"PK": "otra-cosa"},
        solicitud() | {"PK": "USER#"},
    ],
)
def test_un_pk_sin_usuario_falla(item: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        traducir(TipoDeCambio.INSERT, item, None)


def test_un_ejemplo_de_otro_tipo_de_entidad_no_lo_publica_este_traductor() -> None:
    otro = base("TX#2026-12-03#x", "Transaccion")

    assert traducir(TipoDeCambio.INSERT, otro, None) is None


def test_la_importacion_de_otra_persona_lleva_su_propio_usuario() -> None:
    de_otra = {"PK": "USER#otra-persona"}

    evento = traducir(
        TipoDeCambio.MODIFY, importacion("CONFIRMADA") | de_otra, importacion("BORRADOR") | de_otra
    )

    assert evento.usuario_id == "otra-persona"
    assert evento.datos["importacion"]["id"] == ID != OTRO_ID
