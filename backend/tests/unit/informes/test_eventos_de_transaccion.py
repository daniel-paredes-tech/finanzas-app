"""Validación en el borde de los eventos que consume informes (`leer_cambio`)."""

import copy
from datetime import date
from typing import Any

import pytest

from contextos.informes.aplicacion.cambio_de_transaccion import Eliminada, Modificada, Registrada
from contextos.informes.dominio.movimiento import Naturaleza, TipoMovimiento
from contextos.informes.entrada.eventos_de_transaccion import EventoNoValido, leer_cambio

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"


def transaccion(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "id": "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f",
        "fecha": "2026-12-03",
        "version": 2,
        "tipo": "GASTO",
        "importeCentimos": 1250,
        "moneda": "EUR",
        "categoria": "RESTAURANTES",
        "metodoPago": "TARJETA",
        "naturalezaGasto": "VARIABLE",
        "etiquetas": ["viaje", "lisboa"],
        "origen": "MANUAL",
    }
    return base | cambios


def evento(tipo: str = "TransaccionRegistrada", **detalle: Any) -> dict[str, Any]:
    datos: dict[str, Any] = {
        "version": 1,
        "idEvento": "e-1",
        "ocurridoEn": "2026-12-03T10:00:00Z",
        "correlationId": "c-1",
        "usuarioId": USUARIO,
    }
    if tipo == "TransaccionModificada":
        datos |= {"antes": transaccion(version=1), "despues": transaccion()}
    else:
        datos["transaccion"] = transaccion()
    return {"source": "finanzas.transacciones", "detail-type": tipo, "detail": datos | detalle}


def test_registrada() -> None:
    usuario, cambio = leer_cambio(evento())

    assert usuario == USUARIO
    assert isinstance(cambio, Registrada)
    movimiento = cambio.transaccion.movimiento
    assert (movimiento.fecha, movimiento.version, movimiento.tipo) == (
        date(2026, 12, 3),
        2,
        TipoMovimiento.GASTO,
    )
    assert (movimiento.importe_centimos, movimiento.naturaleza) == (1250, Naturaleza.VARIABLE)
    assert cambio.transaccion.etiquetas == ("viaje", "lisboa")


def test_modificada_y_eliminada() -> None:
    _, modificada = leer_cambio(evento("TransaccionModificada"))
    _, eliminada = leer_cambio(evento("TransaccionEliminada"))

    assert isinstance(modificada, Modificada)
    assert (modificada.antes.movimiento.version, modificada.despues.movimiento.version) == (1, 2)
    assert isinstance(eliminada, Eliminada)


def test_un_ingreso_sin_etiquetas() -> None:
    ingreso = transaccion(tipo="INGRESO", categoria="NOMINA", etiquetas=[])
    del ingreso["naturalezaGasto"]

    _, cambio = leer_cambio(evento(transaccion=ingreso))

    assert isinstance(cambio, Registrada)
    assert cambio.transaccion.movimiento.naturaleza is None


def _sin(datos: dict[str, Any], campo: str) -> dict[str, Any]:
    copia = copy.deepcopy(datos)
    del copia[campo]
    return copia


@pytest.mark.parametrize(
    "malo",
    [
        pytest.param(evento() | {"source": "finanzas.plantillas"}, id="otro-source"),
        pytest.param(evento() | {"detail-type": "TransaccionSolicitada"}, id="otro-tipo"),
        pytest.param(evento() | {"detail": "texto"}, id="detail-no-es-un-objeto"),
        pytest.param(evento(version=2), id="version-futura"),
        pytest.param(evento(version=True), id="version-bool"),
        pytest.param(evento(usuarioId=""), id="sin-usuario"),
        pytest.param(evento(transaccion=None), id="sin-transaccion"),
        pytest.param(evento(transaccion=_sin(transaccion(), "fecha")), id="sin-fecha"),
        pytest.param(evento(transaccion=transaccion(fecha="2026-02-30")), id="fecha-imposible"),
        pytest.param(evento(transaccion=transaccion(importeCentimos="1250")), id="importe-texto"),
        pytest.param(evento(transaccion=transaccion(tipo="OTRO")), id="tipo-desconocido"),
        pytest.param(evento(transaccion=transaccion(etiquetas="viaje")), id="etiquetas-texto"),
        pytest.param(
            evento(transaccion=_sin(transaccion(), "naturalezaGasto")), id="gasto-sin-naturaleza"
        ),
        pytest.param(evento("TransaccionModificada", antes=None), id="modificada-sin-antes"),
    ],
)
def test_un_evento_que_no_cumple_el_contrato(malo: dict[str, Any]) -> None:
    with pytest.raises(EventoNoValido):
        leer_cambio(malo)


def test_el_error_no_lleva_valores() -> None:
    with pytest.raises(EventoNoValido) as error:
        leer_cambio(evento(transaccion=transaccion(importeCentimos=-987654)))

    assert "987654" not in str(error.value)
    assert error.value.__cause__ is None


@pytest.mark.parametrize("etiqueta", ["con#almohadilla", "Mayúsculas", "-guion", "", "a" * 31, 7])
def test_una_etiqueta_con_otra_forma_no_vale(etiqueta: object) -> None:
    """La etiqueta va dentro de la clave TAG#...: un # la rompería."""
    with pytest.raises(EventoNoValido):
        leer_cambio(evento(transaccion=transaccion(etiquetas=[etiqueta])))


def test_las_etiquetas_con_tildes_y_enes_valen() -> None:
    _, cambio = leer_cambio(evento(transaccion=transaccion(etiquetas=["año-nuevo", "café"])))

    assert isinstance(cambio, Registrada)
    assert cambio.transaccion.etiquetas == ("año-nuevo", "café")


@pytest.mark.parametrize("usuario", ["con espacio", "a#b", "x" * 129, "ñandú", 7, None])
def test_un_usuario_id_con_otra_forma_no_vale(usuario: object) -> None:
    """Con usuarioId se construye la clave USER#...: un # o un espacio crearía particiones basura
    (revisión de seguridad de la etapa 5, M1)."""
    with pytest.raises(EventoNoValido):
        leer_cambio(evento(usuarioId=usuario))


@pytest.mark.parametrize(
    ("evento_", "esperado"),
    [
        pytest.param({"detail": {"idEvento": "c4ca4238"}}, "c4ca4238", id="valido"),
        pytest.param({"detail": "texto"}, None, id="detail-no-es-un-objeto"),
        pytest.param({"detail": {"idEvento": "con\\nsalto de linea"}}, None, id="con-espacios"),
        pytest.param({"detail": {"idEvento": "x" * 129}}, None, id="demasiado-largo"),
        pytest.param({"detail": {"idEvento": 7}}, None, id="no-es-texto"),
        pytest.param("no es un objeto", None, id="evento-no-es-un-objeto"),
    ],
)
def test_id_evento_para_log(evento_: object, esperado: str | None) -> None:
    from contextos.informes.entrada.eventos_de_transaccion import id_evento_para_log

    assert id_evento_para_log(evento_) == esperado


@pytest.mark.parametrize(
    "despues",
    [
        pytest.param(transaccion(fecha="2026-12-04"), id="otra-fecha"),
        pytest.param(transaccion(id="7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"), id="otro-id"),
    ],
)
def test_una_modificada_de_dos_movimientos_distintos_no_vale(despues: dict[str, Any]) -> None:
    with pytest.raises(EventoNoValido):
        leer_cambio(evento("TransaccionModificada", despues=despues))
