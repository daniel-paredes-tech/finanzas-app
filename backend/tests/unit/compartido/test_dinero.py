"""Tests del tipo Dinero: importes en céntimos enteros, nunca float."""

from decimal import Decimal

import pytest

from compartido.dinero import Dinero, DineroInvalido, MonedasDistintas

# --- Construcción -----------------------------------------------------------


def test_guarda_centimos_y_euro_por_defecto() -> None:
    dinero = Dinero(1234)

    assert dinero.centimos == 1234
    assert dinero.moneda == "EUR"


def test_admite_cero_y_negativos() -> None:
    # Un ahorro puede ser negativo. "Importe > 0" es una regla de Transaccion, no de Dinero.
    assert Dinero(0).centimos == 0
    assert Dinero(-500).centimos == -500


@pytest.mark.parametrize("valor", [12.34, 1.0, Decimal("12"), "1234", True, None])
def test_rechaza_lo_que_no_es_un_entero(valor: object) -> None:
    # bool es subclase de int en Python: Dinero(True) sería 1 céntimo sin querer.
    with pytest.raises(DineroInvalido):
        Dinero(valor)  # type: ignore[arg-type]


@pytest.mark.parametrize("moneda", ["eur", "EURO", "", "E1R"])
def test_rechaza_monedas_que_no_son_un_codigo_iso_4217(moneda: str) -> None:
    with pytest.raises(DineroInvalido):
        Dinero(100, moneda)


def test_admite_hasta_el_mayor_entero_exacto_de_javascript() -> None:
    # 2**53 - 1 (Number.MAX_SAFE_INTEGER): el frontend recibe los céntimos como number.
    assert Dinero(2**53 - 1).centimos == 2**53 - 1
    assert Dinero(-(2**53 - 1)).centimos == -(2**53 - 1)


@pytest.mark.parametrize("centimos", [2**53, -(2**53), 10**38])
def test_rechaza_importes_fuera_del_rango_exacto_de_javascript(centimos: int) -> None:
    with pytest.raises(DineroInvalido):
        Dinero(centimos)


def test_es_inmutable() -> None:
    dinero = Dinero(100)

    with pytest.raises(AttributeError):
        dinero.centimos = 200  # type: ignore[misc]


def test_dos_dinero_con_el_mismo_valor_son_iguales() -> None:
    assert Dinero(100) == Dinero(100)
    assert Dinero(100) != Dinero(100, "USD")


def test_cero() -> None:
    assert Dinero.cero() == Dinero(0)
    assert Dinero.cero("USD") == Dinero(0, "USD")


# --- Desde texto (lo que escribe una persona o trae un CSV) -----------------


@pytest.mark.parametrize(
    ("texto", "centimos"),
    [
        ("12,34", 1234),
        ("12.34", 1234),
        ("12", 1200),
        ("0,05", 5),
        ("  7,50 ", 750),
        ("-3,20", -320),
    ],
)
def test_desde_texto_convierte_a_centimos_sin_pasar_por_float(texto: str, centimos: int) -> None:
    assert Dinero.desde_texto(texto) == Dinero(centimos)


def test_desde_texto_con_un_solo_decimal_son_decenas_de_centimos() -> None:
    # Trampa clásica: "0,1" son 10 céntimos, no 1 (hay que completar a dos decimales).
    assert Dinero.desde_texto("0,1") == Dinero(10)


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "abc",
        "12,345",  # ¿doce euros con 345 o 12.345 €? Ambiguo: se rechaza.
        "1.234,56",  # separador de miles: ambiguo entre formatos, se rechaza.
        "12,",
        ",5",
        "1e3",
        "12 €",
    ],
)
def test_desde_texto_rechaza_formatos_ambiguos_o_invalidos(texto: str) -> None:
    with pytest.raises(DineroInvalido):
        Dinero.desde_texto(texto)


def test_desde_texto_admite_hasta_13_digitos_enteros() -> None:
    assert Dinero.desde_texto("9999999999999,99") == Dinero(999_999_999_999_999)


@pytest.mark.parametrize("texto", ["10000000000000", "1" * 39, "9" * 5000])
def test_desde_texto_rechaza_mas_de_13_digitos_enteros(texto: str) -> None:
    # Se rechaza antes de convertir: un texto enorme no llega a Decimal ni a int.
    with pytest.raises(DineroInvalido):
        Dinero.desde_texto(texto)


@pytest.mark.parametrize("valor", [None, 12, 12.5, b"12"])
def test_desde_texto_rechaza_lo_que_no_es_texto(valor: object) -> None:
    # Un JSON con "importe": null llega como None: debe ser DineroInvalido, no AttributeError.
    with pytest.raises(DineroInvalido):
        Dinero.desde_texto(valor)


def test_desde_texto_acepta_otra_moneda() -> None:
    assert Dinero.desde_texto("1,00", "USD") == Dinero(100, "USD")


# --- Aritmética y comparación ----------------------------------------------


def test_suma_y_resta() -> None:
    assert Dinero(1000) + Dinero(250) == Dinero(1250)
    assert Dinero(1000) - Dinero(250) == Dinero(750)
    assert Dinero(250) - Dinero(1000) == Dinero(-750)


def test_compara_importes_de_la_misma_moneda() -> None:
    assert Dinero(100) < Dinero(200)
    assert Dinero(200) >= Dinero(200)
    assert max(Dinero(100), Dinero(300), Dinero(200)) == Dinero(300)


def test_no_mezcla_monedas() -> None:
    with pytest.raises(MonedasDistintas):
        _ = Dinero(100) + Dinero(100, "USD")
    with pytest.raises(MonedasDistintas):
        _ = Dinero(100) - Dinero(100, "USD")
    with pytest.raises(MonedasDistintas):
        _ = Dinero(100) < Dinero(100, "USD")


def test_no_suma_numeros_sueltos() -> None:
    # Obliga a decir explícitamente que 5 son céntimos: Dinero(5).
    with pytest.raises(TypeError):
        _ = Dinero(100) + 5  # type: ignore[operator]
