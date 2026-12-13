"""De la lectura en bruto de la IA a los datos que ve la persona (ADR 0025)."""

from datetime import date

import pytest

from contextos.tickets.dominio.categoria import CategoriaGasto
from contextos.tickets.dominio.datos_extraidos import DatosExtraidos
from contextos.tickets.dominio.interpretacion import interpretar
from contextos.tickets.dominio.metodo_pago import MetodoPagoDeTicket
from tests.unit.tickets.fabricas import HOY, lectura


def test_la_lectura_del_ticket_de_prueba() -> None:
    assert interpretar(lectura(), HOY) == DatosExtraidos(
        fecha=date(2026, 12, 5),
        importe_centimos=1579,
        categoria=CategoriaGasto.ALIMENTACION,
        metodo_pago=MetodoPagoDeTicket.TARJETA,
        comercio="SUPERMERCADO EJEMPLO S.L.",
    )


def test_una_foto_ilegible_no_tiene_datos() -> None:
    assert interpretar(lectura(legible=False), HOY) is None


def test_legible_pero_sin_nada_que_leer_da_datos_vacios() -> None:
    # La persona lo rellena todo en la revisión: mejor que un FALLIDO que obliga a repetir.
    vacia = lectura(
        fecha_impresa=None, total_impreso=None, comercio=None, categoria=None, metodo_pago=None
    )
    assert interpretar(vacia, HOY) == DatosExtraidos()


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"fecha_impresa": "31/02/2026"}, "fecha"),
        ({"total_impreso": "15,7"}, "importe_centimos"),
        ({"categoria": "SUPERMERCADO"}, "categoria"),  # inventada
        ({"categoria": "NOMINA"}, "categoria"),  # de ingreso
        ({"metodo_pago": "BIZUM"}, "metodo_pago"),
        ({"comercio": "   "}, "comercio"),
        ({"comercio": "Tienda‮abc"}, "comercio"),  # cambio de dirección del texto
        ({"comercio": "Tienda​Ejemplo"}, "comercio"),  # espacio invisible
    ],
)
def test_cada_dato_dudoso_queda_vacio_sin_tocar_los_demas(
    cambios: dict[str, object], campo: str
) -> None:
    datos = interpretar(lectura(**cambios), HOY)

    assert datos is not None
    assert getattr(datos, campo) is None
    otros = {"fecha", "importe_centimos", "categoria", "metodo_pago", "comercio"} - {campo}
    assert all(getattr(datos, otro) is not None for otro in otros)


def test_el_comercio_se_limpia_y_se_recorta() -> None:
    datos = interpretar(lectura(comercio="  SUPER \n  EJEMPLO\t S.L. "), HOY)
    assert datos is not None and datos.comercio == "SUPER EJEMPLO S.L."

    largo = interpretar(lectura(comercio="Tienda " + "x" * 100), HOY)
    assert largo is not None and largo.comercio is not None
    assert len(largo.comercio) == 60
    assert not largo.comercio.endswith(" ")


def test_un_comercio_recortado_no_acaba_en_espacio() -> None:
    datos = interpretar(lectura(comercio="x" * 59 + " yyyy"), HOY)
    assert datos is not None and datos.comercio == "x" * 59
