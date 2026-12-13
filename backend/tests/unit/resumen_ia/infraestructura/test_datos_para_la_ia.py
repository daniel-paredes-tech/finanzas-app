"""Lo único que recibe el modelo: números agregados del mes ya formateados (ADR 0026, D4).

docs/producto.md, "Privacidad": ni transacciones, ni notas, ni comercios, ni el nombre, el email
o el `sub`. Este test fija la lista exacta de campos: añadir uno obliga a cambiarlo (y a pensar
si debe salir de la cuenta).
"""

from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes
from contextos.resumen_ia.infraestructura.datos_para_la_ia import datos_para_la_ia
from tests.unit.resumen_ia.dobles import OCTUBRE, cifras

CAMPOS = {
    "mes",
    "ingresos",
    "gastos",
    "gastosFijos",
    "gastosVariables",
    "ahorro",
    "tasaDeAhorro",
    "numeroDeMovimientos",
    "categoriasPrincipales",
}


def test_los_campos_y_sus_valores() -> None:
    datos = datos_para_la_ia(ResumenDelMes.componer(cifras(), None))

    assert set(datos) == CAMPOS
    assert datos["mes"] == "noviembre de 2026"
    assert datos["ingresos"] == "2.000,00 €"
    assert datos["gastos"] == "1.500,00 €"
    assert datos["gastosFijos"] == "900,00 €"
    assert datos["gastosVariables"] == "600,00 €"
    assert datos["ahorro"] == "500,00 €"
    assert datos["tasaDeAhorro"] == "25,00 %"
    assert datos["numeroDeMovimientos"] == 12
    assert datos["categoriasPrincipales"] == [
        {"categoria": "Vivienda", "importe": "800,00 €", "porcentajeDelGasto": "53,33 %"},
        {"categoria": "Alimentación", "importe": "400,00 €", "porcentajeDelGasto": "26,67 %"},
        {"categoria": "Ocio", "importe": "200,00 €", "porcentajeDelGasto": "13,33 %"},
    ]


def test_con_el_mes_anterior() -> None:
    resumen = ResumenDelMes.componer(cifras(), cifras(OCTUBRE, gastos=120000, tasa=4000))

    datos = datos_para_la_ia(resumen)

    assert set(datos) == CAMPOS | {"mesAnterior"}
    assert datos["mesAnterior"] == {
        "mes": "octubre de 2026",
        "gastos": "1.200,00 €",
        "diferenciaDeGastos": "+300,00 €",
        "variacionDeGastos": "+25,00 %",
        "tasaDeAhorro": "40,00 %",
    }


def test_sin_tasa_ni_variacion_van_como_nulos() -> None:
    anterior = cifras(OCTUBRE, gastos=0, fijos=0, variables=0, por_categoria={}, tasa=None)
    resumen = ResumenDelMes.componer(cifras(tasa=None), anterior)

    datos = datos_para_la_ia(resumen)

    assert datos["tasaDeAhorro"] is None
    assert datos["mesAnterior"]["variacionDeGastos"] is None
    assert datos["mesAnterior"]["tasaDeAhorro"] is None
