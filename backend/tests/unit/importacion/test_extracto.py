"""Lectura de un extracto en CSV (ADR 0020, E1 a E3): cabeceras, filas, errores y rechazos.

Formato: `;` como separador, fecha dd/mm/aaaa, importe con coma decimal y signo (negativo =
gasto), columnas fecha, concepto, importe (obligatorias) y categoria (opcional).
"""

from datetime import date

import pytest

from contextos.importacion.dominio.errores import ArchivoRechazado
from contextos.importacion.dominio.extracto import MAX_FILAS, TipoDeFila, leer_extracto

CABECERA = "fecha;concepto;importe"


def csv(*filas: str, cabecera: str = CABECERA) -> str:
    return "\n".join([cabecera, *filas]) + "\n"


def una_fila(texto: str, cabecera: str = CABECERA):  # type: ignore[no-untyped-def]
    extracto = leer_extracto(csv(texto, cabecera=cabecera))
    assert extracto.errores == (), extracto.errores
    assert len(extracto.filas) == 1
    return extracto.filas[0]


def error_de(texto: str, cabecera: str = CABECERA) -> str:
    extracto = leer_extracto(csv(texto, cabecera=cabecera))
    assert extracto.filas == ()
    assert len(extracto.errores) == 1
    assert extracto.errores[0].fila == 2
    return extracto.errores[0].motivo


# --- Un extracto válido ---------------------------------------------------------------------


def test_un_gasto_y_un_ingreso() -> None:
    extracto = leer_extracto(
        csv("28/11/2026;SUPERMERCADO EJEMPLO;-23,40", "30/11/2026;NOMINA;1.850,00")
    )

    gasto, ingreso = extracto.filas
    assert (gasto.numero, gasto.fecha, gasto.importe_centimos, gasto.concepto) == (
        2,
        date(2026, 11, 28),
        -2340,
        "SUPERMERCADO EJEMPLO",
    )
    assert gasto.tipo is TipoDeFila.GASTO
    assert gasto.categoria == "OTROS_GASTOS"
    assert (ingreso.numero, ingreso.importe_centimos, ingreso.tipo) == (
        3,
        185000,
        TipoDeFila.INGRESO,
    )
    assert ingreso.categoria == "OTROS_INGRESOS"
    assert extracto.filas_totales == 2


@pytest.mark.parametrize(
    "cabecera",
    [
        "Fecha;Concepto;Importe",
        "IMPORTE;fecha;CONCEPTO",  # en cualquier orden
        " fecha ; concepto ; importe ",
        "Fécha;Concépto;Impórte",  # sin distinguir tildes
        "fecha;concepto;importe;saldo",  # columnas que no conoce: se ignoran
    ],
)
def test_las_cabeceras_no_distinguen_mayusculas_tildes_espacios_ni_orden(cabecera: str) -> None:
    columnas = [c.strip().lower().replace("é", "e").replace("ó", "o") for c in cabecera.split(";")]
    valores = {"fecha": "28/11/2026", "concepto": "CAFE", "importe": "-1,50", "saldo": "100,00"}
    fila = una_fila(";".join(valores[c] for c in columnas), cabecera=cabecera)

    assert (fila.fecha, fila.concepto, fila.importe_centimos) == (date(2026, 11, 28), "CAFE", -150)


def test_las_lineas_en_blanco_no_cuentan_pero_los_numeros_de_fila_son_los_del_archivo() -> None:
    extracto = leer_extracto(csv("28/11/2026;A;-1,00", "", ";;", "29/11/2026;B;-2,00"))

    assert [f.numero for f in extracto.filas] == [2, 5]
    assert extracto.filas_totales == 2


def test_un_concepto_entre_comillas_puede_llevar_punto_y_coma() -> None:
    fila = una_fila('28/11/2026;"BAR; CAFÉ ""EL SOL""";-3,00')

    assert fila.concepto == 'BAR; CAFÉ "EL SOL"'


def test_acepta_finales_de_linea_de_windows() -> None:
    extracto = leer_extracto("fecha;concepto;importe\r\n28/11/2026;A;-1,00\r\n")

    assert len(extracto.filas) == 1


# --- Importe --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "centimos"),
    [
        ("-12,50", -1250),
        ("-12,5", -1250),
        ("1.250,00", 125000),
        ("1250", 125000),
        ("+3,5", 350),
        ("-0,01", -1),
        (" -12,50 ", -1250),
        ("-12,50 €", -1250),
        ("-1.000.000,00", -100000000),  # el máximo de un importe
    ],
)
def test_importes_validos(texto: str, centimos: int) -> None:
    assert una_fila(f"28/11/2026;X;{texto}").importe_centimos == centimos


@pytest.mark.parametrize(
    "texto",
    ["12.50", "1,234", "abc", "", "0", "0,00", "-1.000.000,01", "1.25,00", "--5", "5-", "1e3"],
)
def test_importes_no_validos(texto: str) -> None:
    assert "importe" in error_de(f"28/11/2026;X;{texto}").lower()


# --- Fecha ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "fecha"), [("07/12/2026", date(2026, 12, 7)), ("7/1/2026", date(2026, 1, 7))]
)
def test_fechas_validas(texto: str, fecha: date) -> None:
    assert una_fila(f"{texto};X;-1,00").fecha == fecha


@pytest.mark.parametrize(
    "texto", ["2026-12-07", "31/02/2026", "07/12/26", "07-12-2026", "", "32/01/2026"]
)
def test_fechas_no_validas(texto: str) -> None:
    assert "fecha" in error_de(f"{texto};X;-1,00").lower()


# --- Concepto -------------------------------------------------------------------------------


def test_el_concepto_se_limpia_de_espacios_y_caracteres_de_control() -> None:
    assert una_fila("28/11/2026;  PAGO\t  EN \x07 TIENDA  ;-1,00").concepto == "PAGO EN TIENDA"


def test_un_concepto_largo_se_recorta_a_500() -> None:
    assert len(una_fila(f"28/11/2026;{'x' * 600};-1,00").concepto) == 500


def test_un_concepto_vacio_es_un_error_de_la_fila() -> None:
    assert "concepto" in error_de("28/11/2026;   ;-1,00").lower()


# --- Categoría (opcional) -------------------------------------------------------------------

CON_CATEGORIA = "fecha;concepto;importe;categoria"


@pytest.mark.parametrize(
    ("nombre", "importe", "codigo"),
    [
        ("Restaurantes", "-12,00", "RESTAURANTES"),
        ("restaurantes", "-12,00", "RESTAURANTES"),
        ("  OTROS   GASTOS ", "-12,00", "OTROS_GASTOS"),
        ("Educacion", "-12,00", "EDUCACION"),  # sin la tilde también vale
        ("Nómina", "1.000,00", "NOMINA"),
        ("", "-12,00", "OTROS_GASTOS"),  # vacía: la de por defecto
        ("", "12,00", "OTROS_INGRESOS"),
    ],
)
def test_categorias_validas(nombre: str, importe: str, codigo: str) -> None:
    assert una_fila(f"28/11/2026;X;{importe};{nombre}", cabecera=CON_CATEGORIA).categoria == codigo


@pytest.mark.parametrize(
    ("nombre", "importe"),
    [
        ("Inventada", "-12,00"),
        ("Nómina", "-12,00"),
        ("Restaurantes", "12,00"),
        ("RESTAURANTES_", "-1,00"),
    ],
)
def test_categorias_que_no_existen_o_no_son_del_tipo(nombre: str, importe: str) -> None:
    assert (
        "categoría" in error_de(f"28/11/2026;X;{importe};{nombre}", cabecera=CON_CATEGORIA).lower()
    )


# --- Filas incompletas y mensajes -----------------------------------------------------------


def test_una_fila_con_menos_columnas_es_un_error() -> None:
    assert "columnas" in error_de("28/11/2026;SOLO DOS").lower()


def test_los_errores_no_repiten_los_valores_de_la_fila() -> None:
    """El informe es de la persona, pero un motivo podría acabar en un log: sin valores."""
    motivo = error_de("28/11/2026;CONCEPTO SECRETO;-98.765,4x")

    assert "SECRETO" not in motivo and "98" not in motivo


def test_las_filas_validas_y_las_erroneas_se_separan() -> None:
    extracto = leer_extracto(csv("28/11/2026;A;-1,00", "mal;B;-2,00", "29/11/2026;C;3,00"))

    assert [f.numero for f in extracto.filas] == [2, 4]
    assert [e.fila for e in extracto.errores] == [3]
    assert extracto.filas_totales == 3


# --- Rechazo del archivo entero -------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "pista"),
    [
        ("", "vacío"),
        ("fecha;concepto;importe\n", "filas"),
        ("fecha;concepto;importe\n\n;;\n", "filas"),
        ("fecha;concepto\n28/11/2026;A\n", "importe"),
        ("fecha;importe;concepto;fecha\n28/11/2026;-1;A;28/11/2026\n", "repetida"),
        ("fecha,concepto,importe\n28/11/2026,A,-1\n", "separador"),
    ],
)
def test_archivos_rechazados(texto: str, pista: str) -> None:
    with pytest.raises(ArchivoRechazado) as error:
        leer_extracto(texto)

    assert pista in str(error.value).lower()


def test_hasta_500_filas_si_y_501_no() -> None:
    fila = "28/11/2026;X;-1,00"
    assert MAX_FILAS == 500
    assert len(leer_extracto(csv(*[fila] * 500)).filas) == 500
    with pytest.raises(ArchivoRechazado) as error:
        leer_extracto(csv(*[fila] * 501))
    assert "500" in str(error.value)


def test_las_filas_con_error_tambien_cuentan_para_el_limite() -> None:
    with pytest.raises(ArchivoRechazado):
        leer_extracto(csv(*["mal;X;-1,00"] * 501))
