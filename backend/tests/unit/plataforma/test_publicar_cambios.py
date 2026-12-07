"""Caso de uso PublicarCambios con traductores y publicador falsos (ADR 0015)."""

from collections.abc import Mapping, Sequence
from typing import Any

import pytest

from compartido.eventos import EventoTraducido, TipoDeCambio
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem
from plataforma.publicador.aplicacion.evento_de_dominio import EventoDeDominio
from plataforma.publicador.aplicacion.publicar_cambios import Fallo, PublicarCambios


def cambio(n: int, tipo_entidad: str = "Prueba", **imagen: Any) -> CambioDeItem:
    return CambioDeItem(
        id_registro=f"evento-{n}",
        posicion=f"{n:05d}",
        tipo=TipoDeCambio.INSERT,
        nueva={"tipoEntidad": tipo_entidad, "n": n} | imagen,
        vieja=None,
        aproximado_en="2026-12-03T10:00:00Z",
    )


def traductor_de_prueba(
    tipo: TipoDeCambio, nueva: Mapping[str, Any] | None, vieja: Mapping[str, Any] | None
) -> EventoTraducido | None:
    assert nueva is not None
    if nueva.get("roto"):
        raise ValueError("ítem corrupto")
    if nueva.get("sin_evento"):
        return None
    return EventoTraducido(
        fuente="finanzas.prueba",
        nombre="AlgoPaso",
        version=1,
        usuario_id="usuario-1",
        datos={"n": nueva["n"]},
        correlation_id=nueva.get("correlationId"),
        ocurrido_en=nueva.get("ocurridoEn"),
    )


class PublicadorFalso:
    """Guarda cada llamada. `rechazar`: posición (en la llamada número `en_llamada`) a rechazar."""

    def __init__(
        self, rechazar: int | None = None, en_llamada: int = 0, excepcion: bool = False
    ) -> None:
        self.llamadas: list[list[EventoDeDominio]] = []
        self._rechazar = rechazar
        self._en_llamada = en_llamada
        self._excepcion = excepcion

    def publicar(self, eventos: Sequence[EventoDeDominio]) -> int | None:
        numero = len(self.llamadas)
        if self._excepcion and numero == self._en_llamada:
            raise ConnectionError("sin red")
        if self._rechazar is not None and numero == self._en_llamada:
            self.llamadas.append(list(eventos[: self._rechazar]))
            return self._rechazar
        self.llamadas.append(list(eventos))
        return None

    @property
    def publicados(self) -> list[int]:
        return [evento.detalle["n"] for llamada in self.llamadas for evento in llamada]


def caso_de_uso(publicador: PublicadorFalso) -> PublicarCambios:
    return PublicarCambios({"Prueba": traductor_de_prueba}, publicador)


def test_publica_en_orden_y_compone_la_envoltura() -> None:
    publicador = PublicadorFalso()

    resultado = caso_de_uso(publicador).ejecutar(
        [cambio(1, correlationId="peticion-1", ocurridoEn="2026-12-01T08:00:00Z"), cambio(2)]
    )

    assert (resultado.publicados, resultado.ignorados, resultado.fallo) == (2, 0, None)
    primero, segundo = publicador.llamadas[0]
    assert (primero.fuente, primero.nombre) == ("finanzas.prueba", "AlgoPaso")
    assert primero.detalle == {
        "version": 1,
        "idEvento": "evento-1",
        "ocurridoEn": "2026-12-01T08:00:00Z",
        "correlationId": "peticion-1",
        "usuarioId": "usuario-1",
        "n": 1,
    }
    # Sin correlationId ni hora propios: el eventID y la hora del registro.
    assert segundo.detalle["correlationId"] == "evento-2"
    assert segundo.detalle["ocurridoEn"] == "2026-12-03T10:00:00Z"


def test_de_diez_en_diez() -> None:
    publicador = PublicadorFalso()

    resultado = caso_de_uso(publicador).ejecutar([cambio(n) for n in range(23)])

    assert [len(llamada) for llamada in publicador.llamadas] == [10, 10, 3]
    assert publicador.publicados == list(range(23))
    assert resultado.publicados == 23


def test_un_lote_vacio_no_llama_al_bus() -> None:
    publicador = PublicadorFalso()

    resultado = caso_de_uso(publicador).ejecutar([])

    assert publicador.llamadas == []
    assert (resultado.publicados, resultado.fallo) == (0, None)


def test_sin_traductor_o_sin_evento_se_ignora_sin_fallar() -> None:
    publicador = PublicadorFalso()

    resultado = caso_de_uso(publicador).ejecutar(
        [cambio(1), cambio(2, tipo_entidad="IndiceEtiqueta"), cambio(3, sin_evento=True)]
    )

    assert publicador.publicados == [1]
    assert (resultado.publicados, resultado.ignorados, resultado.fallo) == (1, 2, None)


def test_un_cambio_sin_imagenes_se_ignora() -> None:
    vacio = CambioDeItem("evento-9", "00009", TipoDeCambio.REMOVE, None, None, "x")

    resultado = caso_de_uso(PublicadorFalso()).ejecutar([vacio])

    assert (resultado.ignorados, resultado.fallo) == (1, None)


def test_un_item_que_no_se_traduce_para_el_lote_ahi() -> None:
    """Lo anterior se publica; desde el roto, se reintenta (Lambda lo reenvía con lo siguiente)."""
    publicador = PublicadorFalso()

    resultado = caso_de_uso(publicador).ejecutar([cambio(1), cambio(2, roto=True), cambio(3)])

    assert publicador.publicados == [1]
    assert resultado.fallo == Fallo("00002", "ValueError")
    assert resultado.publicados == 1


def test_un_rechazo_parcial_devuelve_el_primer_evento_no_publicado() -> None:
    publicador = PublicadorFalso(rechazar=4, en_llamada=1)

    resultado = caso_de_uso(publicador).ejecutar([cambio(n) for n in range(25)])

    # Primera tanda entera (0-9), de la segunda solo 10-13; la tercera ni se intenta.
    assert publicador.publicados == list(range(14))
    assert len(publicador.llamadas) == 2
    assert resultado.fallo == Fallo("00014", "EntradaRechazada")
    assert resultado.publicados == 14


def test_si_falla_la_llamada_entera_se_reintenta_desde_su_primer_evento() -> None:
    publicador = PublicadorFalso(excepcion=True, en_llamada=1)

    resultado = caso_de_uso(publicador).ejecutar([cambio(n) for n in range(15)])

    assert publicador.publicados == list(range(10))
    assert resultado.fallo == Fallo("00010", "ConnectionError")
    assert resultado.publicados == 10


def test_un_rechazo_antes_de_un_item_roto_gana_el_primero() -> None:
    publicador = PublicadorFalso(rechazar=0, en_llamada=0)

    resultado = caso_de_uso(publicador).ejecutar([cambio(1), cambio(2), cambio(3, roto=True)])

    assert resultado.fallo == Fallo("00001", "EntradaRechazada")
    assert resultado.publicados == 0


@pytest.mark.parametrize("tipo_entidad", [None, 7, ["Prueba"]])
def test_un_tipo_entidad_que_no_es_texto_se_ignora(tipo_entidad: object) -> None:
    raro = CambioDeItem(
        "evento-1", "00001", TipoDeCambio.INSERT, {"tipoEntidad": tipo_entidad}, None, "x"
    )

    resultado = caso_de_uso(PublicadorFalso()).ejecutar([raro])

    assert (resultado.ignorados, resultado.fallo) == (1, None)


def test_un_traductor_no_puede_pisar_la_envoltura() -> None:
    """Revisión de arquitectura de la etapa 5, M1: con `envoltura | datos`, un `idEvento` en los
    datos pisaría en silencio el del stream (y el esquema no lo vería)."""
    from plataforma.publicador.aplicacion.evento_de_dominio import componer

    traducido = EventoTraducido("finanzas.prueba", "AlgoPaso", 1, "u", {"idEvento": "otro"})

    with pytest.raises(ValueError):
        componer(cambio(1), traducido)
