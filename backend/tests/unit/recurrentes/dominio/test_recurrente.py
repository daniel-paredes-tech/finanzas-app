"""Tests de DatosRecurrente y Recurrente: reglas por tipo, día, marca del mes y versión."""

from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import pytest

from compartido.mes import Mes
from contextos.recurrentes.dominio.errores import RecurrenteInvalido
from contextos.recurrentes.dominio.recurrente import Recurrente
from contextos.recurrentes.dominio.tipo import Tipo
from tests.unit.recurrentes.fabricas import ID, INICIO, datos


def campos_con_error(**cambios: Any) -> list[str]:
    with pytest.raises(RecurrenteInvalido) as error:
        datos(**cambios)
    return [e.campo for e in error.value.errores]


def test_gasto_e_ingreso_validos() -> None:
    assert datos().tipo is Tipo.GASTO
    nomina = datos(tipo="INGRESO", categoria="NOMINA", naturaleza_gasto=None, dia_del_mes=31)
    assert (nomina.tipo, nomina.naturaleza_gasto, nomina.dia_del_mes) == (Tipo.INGRESO, None, 31)


def test_el_nombre_se_recorta() -> None:
    assert datos(nombre="  Alquiler  ").nombre == "Alquiler"


@pytest.mark.parametrize(
    ("cambios", "campo"),
    [
        ({"nombre": ""}, "nombre"),
        ({"nombre": "   "}, "nombre"),
        ({"nombre": "x" * 41}, "nombre"),
        ({"nombre": "Alquiler\npiso"}, "nombre"),
        ({"nombre": 3}, "nombre"),
        ({"importe_centimos": 0}, "importe_centimos"),
        ({"importe_centimos": 100_000_001}, "importe_centimos"),
        ({"importe_centimos": True}, "importe_centimos"),
        ({"importe_centimos": 12.5}, "importe_centimos"),
        ({"importe_centimos": None}, "importe_centimos"),
        ({"metodo_pago": None}, "metodo_pago"),
        ({"metodo_pago": "CHEQUE"}, "metodo_pago"),
        ({"categoria": "NOMINA"}, "categoria"),
        ({"naturaleza_gasto": None}, "naturaleza_gasto"),
        ({"dia_del_mes": 0}, "dia_del_mes"),
        ({"dia_del_mes": 32}, "dia_del_mes"),
        ({"dia_del_mes": "1"}, "dia_del_mes"),
        ({"activo": "true"}, "activo"),
        ({"activo": 1}, "activo"),
    ],
)
def test_campos_invalidos(cambios: dict[str, Any], campo: str) -> None:
    assert campos_con_error(**cambios) == [campo]


def test_un_ingreso_no_lleva_naturaleza() -> None:
    assert campos_con_error(tipo="INGRESO", categoria="NOMINA") == ["naturaleza_gasto"]


def test_devuelve_todos_los_errores_a_la_vez() -> None:
    assert campos_con_error(nombre="", importe_centimos=0, dia_del_mes=40) == [
        "nombre",
        "importe_centimos",
        "dia_del_mes",
    ]


def test_los_errores_no_llevan_el_importe() -> None:
    with pytest.raises(RecurrenteInvalido) as error:
        datos(importe_centimos=-987654)

    assert "987654" not in str(error.value)


def test_crear_empieza_sin_mes_generado() -> None:
    recurrente = Recurrente.crear(ID, datos(), INICIO)

    assert (recurrente.version, recurrente.ultimo_mes_generado) == (1, None)


def test_editar_conserva_la_marca_del_mes() -> None:
    generado = replace(
        Recurrente.crear(ID, datos(), INICIO),
        ultimo_mes_generado=Mes(2026, 12),
        ultima_fecha_generada=date(2026, 12, 1),
        version=2,
    )

    editado = generado.editar(datos(dia_del_mes=20), INICIO + timedelta(hours=1))

    assert editado.version == 3
    assert editado.datos.dia_del_mes == 20
    assert (editado.ultimo_mes_generado, editado.ultima_fecha_generada) == (
        Mes(2026, 12),
        date(2026, 12, 1),
    )


@pytest.mark.parametrize(
    ("mes", "fecha"),
    [(Mes(2026, 12), None), (None, date(2026, 12, 1)), (Mes(2026, 12), date(2026, 11, 30))],
)
def test_la_marca_va_siempre_con_una_fecha_de_su_mes(mes: Mes | None, fecha: date | None) -> None:
    with pytest.raises(RecurrenteInvalido):
        Recurrente(ID, datos(), mes, fecha, 1, INICIO, INICIO)


@pytest.mark.parametrize("id_", ["rec-1", "0A1B2C3D-4E5F-4A6B-9C7D-8E9F0A1B2C3D"])
def test_id_invalido(id_: str) -> None:
    with pytest.raises(RecurrenteInvalido):
        Recurrente.crear(id_, datos(), INICIO)


# --- Etiquetas (mantenimiento 02) ---------------------------------------------------------


def test_sin_etiquetas_por_defecto() -> None:
    assert datos().etiquetas == ()


def test_las_etiquetas_se_normalizan_y_sin_repetir() -> None:
    assert datos(etiquetas=["#Casa", "casa", " Luz  Gas "]).etiquetas == ("casa", "luz-gas")


@pytest.mark.parametrize(
    ("etiquetas", "campos"),
    [
        (["#"], ["etiquetas[0]"]),
        (["ok", 7], ["etiquetas[1]"]),
        ("casa", ["etiquetas"]),  # un texto suelto no es una lista
        ([f"e{n}" for n in range(11)], ["etiquetas"]),
    ],
)
def test_etiquetas_invalidas(etiquetas: object, campos: list[str]) -> None:
    assert campos_con_error(etiquetas=etiquetas) == campos


def test_el_constructor_exige_etiquetas_normalizadas() -> None:
    with pytest.raises(RecurrenteInvalido):
        replace(datos(), etiquetas=("Casa",))
