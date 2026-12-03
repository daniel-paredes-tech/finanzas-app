"""Tests de DatosTransaccion: los campos editables de una transacción y sus reglas."""

from datetime import date
from typing import Any

import pytest

from compartido.dinero import Dinero
from contextos.transacciones.dominio.categoria import Categoria
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.errores import TransaccionInvalida
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.naturaleza_gasto import NaturalezaGasto
from contextos.transacciones.dominio.tipo import Tipo


def valores_gasto(**cambios: Any) -> dict[str, Any]:
    """Valores como llegan del borde (JSON ya leído): textos, enteros, listas y None."""
    base: dict[str, Any] = {
        "fecha": "2026-12-03",
        "tipo": "GASTO",
        "importe_centimos": 1250,
        "categoria": "RESTAURANTES",
        "metodo_pago": "TARJETA",
        "naturaleza_gasto": "VARIABLE",
        "etiquetas": ["#Viaje Lisboa"],
        "nota": "  Cena  ",
    }
    return base | cambios


def valores_ingreso(**cambios: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "fecha": "2026-12-01",
        "tipo": "INGRESO",
        "importe_centimos": 180000,
        "categoria": "NOMINA",
        "metodo_pago": "TRANSFERENCIA",
        "naturaleza_gasto": None,
        "etiquetas": None,
        "nota": None,
    }
    return base | cambios


def campos_con_error(**valores: Any) -> list[str]:
    with pytest.raises(TransaccionInvalida) as error:
        DatosTransaccion.desde_valores(**valores)
    return [e.campo for e in error.value.errores]


# --- Desde los valores del borde -------------------------------------------------------


def test_lee_un_gasto_y_normaliza_etiquetas_y_nota() -> None:
    datos = DatosTransaccion.desde_valores(**valores_gasto())

    assert datos == DatosTransaccion(
        fecha=date(2026, 12, 3),
        tipo=Tipo.GASTO,
        importe=Dinero(1250),
        categoria=Categoria.RESTAURANTES,
        metodo_pago=MetodoPago.TARJETA,
        naturaleza_gasto=NaturalezaGasto.VARIABLE,
        etiquetas=("viaje-lisboa",),
        nota="Cena",
    )


def test_lee_un_ingreso_sin_naturaleza_etiquetas_ni_nota() -> None:
    datos = DatosTransaccion.desde_valores(**valores_ingreso())

    assert datos.tipo is Tipo.INGRESO
    assert datos.naturaleza_gasto is None
    assert datos.etiquetas == ()
    assert datos.nota is None


def test_una_nota_en_blanco_es_que_no_hay_nota() -> None:
    assert DatosTransaccion.desde_valores(**valores_gasto(nota="   ")).nota is None


@pytest.mark.parametrize(
    ("cambio", "campo"),
    [
        ({"fecha": "2026-02-30"}, "fecha"),
        ({"fecha": "03/12/2026"}, "fecha"),
        ({"fecha": "20261203"}, "fecha"),  # date.fromisoformat lo aceptaría: aquí no
        ({"fecha": "2026-12-03T10:00:00"}, "fecha"),
        ({"fecha": None}, "fecha"),
        ({"tipo": "TRASPASO"}, "tipo"),
        ({"tipo": "gasto"}, "tipo"),
        ({"importe_centimos": 0}, "importe_centimos"),
        ({"importe_centimos": -100}, "importe_centimos"),
        ({"importe_centimos": 100_000_001}, "importe_centimos"),
        ({"importe_centimos": 12.5}, "importe_centimos"),
        ({"importe_centimos": "1250"}, "importe_centimos"),
        ({"importe_centimos": True}, "importe_centimos"),
        ({"categoria": "NOMINA"}, "categoria"),  # categoría de ingreso en un gasto
        ({"categoria": "CAPRICHOS"}, "categoria"),
        ({"metodo_pago": "DOMICILIACION"}, "metodo_pago"),
        ({"naturaleza_gasto": None}, "naturaleza_gasto"),
        ({"naturaleza_gasto": "A_VECES"}, "naturaleza_gasto"),
        ({"etiquetas": ["mal_formada"]}, "etiquetas[0]"),
        ({"nota": "x" * 501}, "nota"),
        ({"nota": 7}, "nota"),
        ({"nota": "con\x00nulo"}, "nota"),
        ({"nota": "con\x1bescape"}, "nota"),
        ({"nota": "con \u202eal reves"}, "nota"),  # cambio de dirección del texto (bidi)
        ({"fecha": "2026-02-29"}, "fecha"),  # 2026 no es bisiesto
    ],
)
def test_rechaza_un_gasto_invalido_diciendo_el_campo(cambio: dict[str, Any], campo: str) -> None:
    assert campos_con_error(**valores_gasto(**cambio)) == [campo]


def test_29_de_febrero_de_un_bisiesto() -> None:
    datos = DatosTransaccion.desde_valores(**valores_gasto(fecha="2028-02-29"))

    assert datos.fecha == date(2028, 2, 29)


def test_la_nota_admite_saltos_de_linea_y_tabuladores() -> None:
    datos = DatosTransaccion.desde_valores(**valores_gasto(nota="Cena\n\tcon amigos"))

    assert datos.nota == "Cena\n\tcon amigos"


def test_importe_maximo_admitido() -> None:
    datos = DatosTransaccion.desde_valores(**valores_gasto(importe_centimos=100_000_000))

    assert datos.importe == Dinero(100_000_000)


def test_nota_de_500_caracteres_despues_de_quitar_espacios() -> None:
    nota = "x" * 500
    datos = DatosTransaccion.desde_valores(**valores_gasto(nota=f"  {nota}  "))

    assert datos.nota == nota


def test_un_ingreso_no_lleva_naturaleza_ni_categoria_de_gasto() -> None:
    assert campos_con_error(**valores_ingreso(naturaleza_gasto="FIJO")) == ["naturaleza_gasto"]
    assert campos_con_error(**valores_ingreso(categoria="OCIO")) == ["categoria"]


def test_devuelve_todos_los_errores_a_la_vez() -> None:
    # Mejor para quien rellena el formulario: corrige todo de una vez.
    campos = campos_con_error(
        **valores_gasto(importe_centimos=0, metodo_pago="CHEQUE", nota="x" * 501)
    )

    assert campos == ["importe_centimos", "metodo_pago", "nota"]


def test_con_un_tipo_invalido_no_se_comprueba_la_categoria() -> None:
    # Sin un tipo válido no se sabe qué lista aplicar: el error es solo del tipo.
    assert campos_con_error(**valores_gasto(tipo="OTRO", categoria="NOMINA")) == ["tipo"]


def test_los_mensajes_no_incluyen_el_importe() -> None:
    # Pueden acabar en los logs (docs/producto.md, "Privacidad").
    with pytest.raises(TransaccionInvalida) as error:
        DatosTransaccion.desde_valores(**valores_gasto(importe_centimos=987654321))

    assert "987654321" not in str(error.value)
    assert all("987654321" not in e.mensaje for e in error.value.errores)


# --- Construcción directa (las invariantes también se cumplen sin pasar por el borde) ---


def test_la_construccion_directa_tambien_valida() -> None:
    with pytest.raises(TransaccionInvalida):
        DatosTransaccion(
            fecha=date(2026, 12, 1),
            tipo=Tipo.INGRESO,
            importe=Dinero(100),
            categoria=Categoria.OCIO,
            metodo_pago=MetodoPago.BIZUM,
            naturaleza_gasto=None,
            etiquetas=(),
            nota=None,
        )


def test_la_construccion_directa_exige_etiquetas_ya_normalizadas() -> None:
    with pytest.raises(TransaccionInvalida):
        DatosTransaccion(
            fecha=date(2026, 12, 1),
            tipo=Tipo.GASTO,
            importe=Dinero(100),
            categoria=Categoria.OCIO,
            metodo_pago=MetodoPago.BIZUM,
            naturaleza_gasto=NaturalezaGasto.VARIABLE,
            etiquetas=("#Sin Normalizar",),
            nota=None,
        )


@pytest.mark.parametrize("nota", [7, "con\x00nulo"])
def test_la_construccion_directa_valida_la_nota(nota: object) -> None:
    # Un ítem corrupto (p. ej. una nota guardada como número) debe ser TransaccionInvalida,
    # no un AttributeError al hacer .strip().
    with pytest.raises(TransaccionInvalida):
        DatosTransaccion(
            fecha=date(2026, 12, 1),
            tipo=Tipo.GASTO,
            importe=Dinero(100),
            categoria=Categoria.OCIO,
            metodo_pago=MetodoPago.BIZUM,
            naturaleza_gasto=NaturalezaGasto.VARIABLE,
            etiquetas=(),
            nota=nota,  # type: ignore[arg-type]
        )


def test_solo_euros() -> None:
    with pytest.raises(TransaccionInvalida):
        DatosTransaccion(
            fecha=date(2026, 12, 1),
            tipo=Tipo.GASTO,
            importe=Dinero(100, "USD"),
            categoria=Categoria.OCIO,
            metodo_pago=MetodoPago.BIZUM,
            naturaleza_gasto=NaturalezaGasto.VARIABLE,
            etiquetas=(),
            nota=None,
        )
