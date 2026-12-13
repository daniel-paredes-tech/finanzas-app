"""Tests de la entidad Transaccion: identidad, versión y ciclo de vida."""

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from compartido.mes import Mes
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.errores import TransaccionInvalida
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion

ID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"
ID_PLANTILLA = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
AHORA = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)
LUEGO = AHORA + timedelta(minutes=5)


def datos(**cambios: object) -> DatosTransaccion:
    valores: dict[str, object] = {
        "fecha": "2026-12-03",
        "tipo": "GASTO",
        "importe_centimos": 1250,
        "categoria": "RESTAURANTES",
        "metodo_pago": "TARJETA",
        "naturaleza_gasto": "VARIABLE",
        "etiquetas": ["viaje", "lisboa"],
        "nota": None,
    }
    return DatosTransaccion.desde_valores(**(valores | cambios))


# --- Registrar ---------------------------------------------------------------------


def test_registrar_crea_la_version_1_manual() -> None:
    transaccion = Transaccion.registrar(ID, datos(), AHORA)

    assert transaccion.id == ID
    assert transaccion.datos == datos()
    assert transaccion.origen is Origen.MANUAL
    assert transaccion.version == 1
    assert transaccion.creado_en == AHORA
    assert transaccion.actualizado_en == AHORA


def test_atajos_a_la_fecha_y_al_mes() -> None:
    transaccion = Transaccion.registrar(ID, datos(fecha="2026-11-30"), AHORA)

    assert transaccion.fecha == date(2026, 11, 30)
    assert transaccion.mes == Mes(2026, 11)


@pytest.mark.parametrize("id_", ["123", ID.upper(), "", f"{ID}\n", "REC-abc-2026-12"])
def test_una_transaccion_manual_exige_un_uuid_v4(id_: str) -> None:
    with pytest.raises(TransaccionInvalida):
        Transaccion.registrar(id_, datos(), AHORA)


def test_otros_origenes_admiten_ids_deterministas_pero_nunca_con_almohadilla() -> None:
    # ADR 0005: recurrentes e importación usan IDs deterministas. '#' separa las partes de
    # la SK (TX#<fecha>#<id>), así que dentro del id rompería las claves.
    recurrente = Transaccion(
        id="REC-abc-2026-12",
        datos=datos(),
        origen=Origen.RECURRENTE,
        version=1,
        creado_en=AHORA,
        actualizado_en=AHORA,
        origen_id="abc",
    )
    assert recurrente.id == "REC-abc-2026-12"

    with pytest.raises(TransaccionInvalida):
        replace(recurrente, id="REC#abc")


@pytest.mark.parametrize(
    ("id_", "origen"),
    [("IMP-0f1e2d", Origen.RECURRENTE), ("REC-abc-2026-12", Origen.IMPORTACION)],
)
def test_el_prefijo_del_id_tiene_que_ser_el_de_su_origen(id_: str, origen: Origen) -> None:
    """ADR 0020, E7: un IMP- solo viene de importacion y un REC- solo de recurrentes."""
    with pytest.raises(TransaccionInvalida) as error:
        Transaccion(
            id=id_,
            datos=datos(),
            origen=origen,
            version=1,
            creado_en=AHORA,
            actualizado_en=AHORA,
            origen_id="abc",
        )
    assert [e.campo for e in error.value.errores] == ["id"]


# --- Origen (ADR 0005) ------------------------------------------------------------------


def test_registrar_desde_una_plantilla() -> None:
    transaccion = Transaccion.registrar(
        ID, datos(), AHORA, origen=Origen.PLANTILLA, origen_id=ID_PLANTILLA
    )

    assert (transaccion.origen, transaccion.origen_id) == (Origen.PLANTILLA, ID_PLANTILLA)


def test_una_manual_no_tiene_origen_id() -> None:
    assert Transaccion.registrar(ID, datos(), AHORA).origen_id is None
    with pytest.raises(TransaccionInvalida) as error:
        Transaccion.registrar(ID, datos(), AHORA, origen_id=ID_PLANTILLA)
    assert [e.campo for e in error.value.errores] == ["origen_id"]


@pytest.mark.parametrize(
    ("id_", "origen_id", "campo"),
    [
        (ID, None, "origen_id"),  # sin la plantilla de la que viene
        (ID, "tpl-1", "origen_id"),  # las plantillas tienen UUID v4
        ("REC-abc-2026-12", ID_PLANTILLA, "id"),  # el id lo genera el cliente: UUID v4
    ],
)
def test_reglas_de_una_transaccion_desde_plantilla(
    id_: str, origen_id: str | None, campo: str
) -> None:
    with pytest.raises(TransaccionInvalida) as error:
        Transaccion.registrar(id_, datos(), AHORA, origen=Origen.PLANTILLA, origen_id=origen_id)
    assert [e.campo for e in error.value.errores] == [campo]


def test_registrar_desde_un_ticket_con_su_mismo_id() -> None:
    # ADR 0024: confirmar dos veces el mismo ticket choca con el mismo id y no duplica.
    transaccion = Transaccion.registrar(ID, datos(), AHORA, origen=Origen.TICKET, origen_id=ID)

    assert (transaccion.origen, transaccion.origen_id) == (Origen.TICKET, ID)


@pytest.mark.parametrize(
    "origen_id",
    [None, ID_PLANTILLA, "t-1", ID.upper()],
    ids=["sin ticket", "otro id", "no es UUID", "mayúsculas"],
)
def test_desde_un_ticket_el_origen_id_es_el_propio_id(origen_id: str | None) -> None:
    with pytest.raises(TransaccionInvalida) as error:
        Transaccion.registrar(ID, datos(), AHORA, origen=Origen.TICKET, origen_id=origen_id)
    assert [e.campo for e in error.value.errores] == ["origen_id"]


def test_desde_un_ticket_el_id_lo_genera_el_cliente() -> None:
    with pytest.raises(TransaccionInvalida) as error:
        Transaccion.registrar(
            "REC-abc-2026-12", datos(), AHORA, origen=Origen.TICKET, origen_id="REC-abc-2026-12"
        )
    assert "id" in [e.campo for e in error.value.errores]


@pytest.mark.parametrize("origen_id", [None, "", "abc#def", "x" * 129])
def test_los_origenes_del_sistema_exigen_un_origen_id_seguro(origen_id: str | None) -> None:
    with pytest.raises(TransaccionInvalida):
        Transaccion(
            id="REC-abc-2026-12",
            datos=datos(),
            origen=Origen.RECURRENTE,
            version=1,
            creado_en=AHORA,
            actualizado_en=AHORA,
            origen_id=origen_id,
        )


def test_editar_conserva_el_origen_id() -> None:
    original = Transaccion.registrar(
        ID, datos(), AHORA, origen=Origen.PLANTILLA, origen_id=ID_PLANTILLA
    )

    editada = original.editar(datos(importe_centimos=900), LUEGO)

    assert (editada.origen, editada.origen_id) == (Origen.PLANTILLA, ID_PLANTILLA)


@pytest.mark.parametrize(
    "instante",
    [
        datetime(2026, 12, 3, 10, 0),
        datetime(2026, 12, 3, 11, 0, tzinfo=timezone(timedelta(hours=1))),
    ],
)
def test_los_instantes_deben_estar_en_utc(instante: datetime) -> None:
    # docs/modelo-datos.md: creadoEn y actualizadoEn en UTC. Sin zona, o en otra, se rechaza.
    with pytest.raises(TransaccionInvalida):
        Transaccion.registrar(ID, datos(), instante)


@pytest.mark.parametrize("version", [0, -1, True])
def test_la_version_es_un_entero_desde_1(version: int) -> None:
    with pytest.raises(TransaccionInvalida):
        replace(Transaccion.registrar(ID, datos(), AHORA), version=version)


def test_actualizado_no_puede_ser_anterior_a_creado() -> None:
    with pytest.raises(TransaccionInvalida):
        replace(Transaccion.registrar(ID, datos(), LUEGO), actualizado_en=AHORA)


# --- Editar ------------------------------------------------------------------------


def test_editar_sube_la_version_y_conserva_identidad_origen_y_creacion() -> None:
    original = Transaccion.registrar(ID, datos(), AHORA)
    nuevos = datos(metodo_pago="EFECTIVO", importe_centimos=900)

    editada = original.editar(nuevos, LUEGO)

    assert editada.datos == nuevos
    assert editada.datos.metodo_pago is MetodoPago.EFECTIVO
    assert editada.version == 2
    assert (editada.id, editada.origen, editada.creado_en) == (ID, Origen.MANUAL, AHORA)
    assert editada.actualizado_en == LUEGO
    assert original.version == 1  # inmutable: editar devuelve otra


def test_editar_puede_cambiar_la_fecha() -> None:
    original = Transaccion.registrar(ID, datos(), AHORA)

    editada = original.editar(datos(fecha="2026-11-28"), LUEGO)

    assert editada.fecha == date(2026, 11, 28)
    assert editada.id == ID


def test_es_inmutable() -> None:
    transaccion = Transaccion.registrar(ID, datos(), AHORA)

    with pytest.raises(AttributeError):
        transaccion.version = 5  # type: ignore[misc]


# --- Consultas que usa el listado --------------------------------------------------


def test_tiene_etiqueta() -> None:
    transaccion = Transaccion.registrar(ID, datos(), AHORA)

    assert transaccion.tiene_etiqueta("viaje")
    assert not transaccion.tiene_etiqueta("comida")
