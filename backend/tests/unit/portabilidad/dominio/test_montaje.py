"""El montaje del ZIP y el CSV de una exportación (plan 3.6 y 8; ADR 0036).

Interfaz que fijan estos tests:
- `dominio.montaje.montar_zip(partes, exportado_en)` -> bytes del ZIP. `partes` es
  `{contexto: parte}` con las 4 partes tal como las escribe cada contexto (`{"formatVersion": 1,
  "<contexto>": [...]}`); `exportado_en` es el `creadoEn` de la exportación (instante UTC).
  Lanza `dominio.errores.ParteNoValida` (atributo `contexto`) si una parte falta o no cumple su
  contrato.
- El ZIP es **determinista** (mismas partes, mismos bytes, en cualquier orden de entrada): tres
  entradas en este orden (`LEEME.txt`, `datos.json`, `transacciones.csv`), fecha de cada entrada
  = `exportado_en`, JSON con claves ordenadas y listas ordenadas (transacciones por fecha e id,
  plantillas por orden e id, presupuestos por categoría, recurrentes por id).
- `dominio.csv_transacciones.csv_de_transacciones(transacciones)` -> bytes UTF-8 con BOM, `;` como
  separador, columnas `fecha;tipo;importe;categoria;metodo;naturaleza;concepto;etiquetas;origen`.
  Las columnas `tipo`, `metodo`, `naturaleza` y `origen` llevan el código en mayúsculas o su nombre
  (el test no distingue mayúsculas); `fecha` es `dd/mm/aaaa`; `importe` lleva coma decimal, punto de
  millares y signo `-` en los gastos; `categoria` es el nombre en español; `concepto` es la nota.
- Inyección de fórmulas: una celda de texto (`concepto`, `etiquetas`) que empieza por `=`, `+`,
  `-`, `@`, tabulador o retorno de carro lleva delante un `'`.
"""

import csv
import io
import json
import zipfile
from datetime import UTC, datetime
from typing import Any

import pytest

from tests.unit.portabilidad.bateria import (
    archivo_completo,
    ingreso,
    plantilla,
    presupuesto,
    recurrente,
    transaccion,
    uuid_n,
)
from tests.unit.portabilidad.fabricas import dominio

EXPORTADO = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
CABECERA = ["fecha", "tipo", "importe", "categoria", "metodo", "naturaleza", "concepto"]
CABECERA += ["etiquetas", "origen"]


def partes(datos: dict[str, Any] | None = None) -> dict[str, Any]:
    base = datos or archivo_completo()
    return {
        contexto: {"formatVersion": 1, contexto: base[contexto]}
        for contexto in ("transacciones", "plantillas", "presupuestos", "recurrentes")
    }


def montar(entrada: dict[str, Any] | None = None) -> bytes:
    resultado: bytes = dominio("montaje").montar_zip(entrada or partes(), EXPORTADO)
    return resultado


def abrir(contenido: bytes) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(contenido))


def filas_del_csv(transacciones: list[Any]) -> list[list[str]]:
    bruto: bytes = dominio("csv_transacciones").csv_de_transacciones(transacciones)
    texto = bruto.decode("utf-8-sig")
    return list(csv.reader(io.StringIO(texto, newline=""), delimiter=";"))


# --- El ZIP -----------------------------------------------------------------------------------


def test_el_zip_tiene_tres_entradas_en_orden_con_la_fecha_de_la_exportacion() -> None:
    with abrir(montar()) as zf:
        assert zf.namelist() == ["LEEME.txt", "datos.json", "transacciones.csv"]
        assert {zf.getinfo(n).date_time for n in zf.namelist()} == {(2026, 12, 20, 10, 0, 0)}


def test_datos_json_es_el_archivo_de_portabilidad_completo() -> None:
    with abrir(montar()) as zf:
        datos = json.loads(zf.read("datos.json"))

    assert datos["formatVersion"] == 1
    assert datos["app"] == "finanzas-app"
    assert datos["exportadoEn"] == "2026-12-20T10:00:00Z"
    assert len(datos["transacciones"]) == 6
    assert len(datos["plantillas"]) == 2
    assert len(datos["presupuestos"]) == 2
    assert len(datos["recurrentes"]) == 2


def test_el_leeme_es_texto_legible_y_no_lleva_datos_de_la_persona() -> None:
    with abrir(montar()) as zf:
        texto = zf.read("LEEME.txt").decode("utf-8")

    assert texto.strip()
    assert "Cena con amigos" not in texto and "1250" not in texto


def test_mismas_partes_mismos_bytes_dos_veces() -> None:
    assert montar() == montar()


def test_mismos_bytes_aunque_las_listas_lleguen_en_otro_orden() -> None:
    original = archivo_completo()
    desordenado = {
        clave: list(reversed(valor)) if isinstance(valor, list) else valor
        for clave, valor in original.items()
    }

    assert montar(partes(original)) == montar(partes(desordenado))


def test_mismos_bytes_aunque_las_claves_de_cada_objeto_lleguen_en_otro_orden() -> None:
    original = archivo_completo()
    al_reves = json.loads(json.dumps(original))
    al_reves["transacciones"] = [dict(reversed(t.items())) for t in al_reves["transacciones"]]

    assert montar(partes(original)) == montar(partes(al_reves))


def test_las_listas_salen_ordenadas() -> None:
    entrada = archivo_completo() | {
        "transacciones": [
            transaccion(3, fecha="2026-12-05"),
            transaccion(2, fecha="2026-12-01"),
            transaccion(1, fecha="2026-12-05"),
        ],
        "plantillas": [plantilla(2, orden=1), plantilla(1, orden=1), plantilla(3, orden=0)],
        "presupuestos": [presupuesto("TRANSPORTE"), presupuesto("OCIO")],
        "recurrentes": [recurrente(2), recurrente(1)],
    }
    with abrir(montar(partes(entrada))) as zf:
        datos = json.loads(zf.read("datos.json"))

    assert [t["id"] for t in datos["transacciones"]] == [uuid_n(2), uuid_n(1), uuid_n(3)]
    assert [p["id"] for p in datos["plantillas"]] == [uuid_n(1003), uuid_n(1001), uuid_n(1002)]
    assert [p["categoria"] for p in datos["presupuestos"]] == ["OCIO", "TRANSPORTE"]
    assert [r["id"] for r in datos["recurrentes"]] == [uuid_n(2001), uuid_n(2002)]


def test_las_claves_del_json_van_ordenadas() -> None:
    with abrir(montar()) as zf:
        datos = json.loads(zf.read("datos.json"))

    assert list(datos) == sorted(datos)
    assert all(list(t) == sorted(t) for t in datos["transacciones"])


def test_cambia_la_fecha_de_las_entradas_con_la_de_la_exportacion() -> None:
    otro = dominio("montaje").montar_zip(partes(), datetime(2027, 1, 2, 3, 4, 6, tzinfo=UTC))

    with abrir(otro) as zf:
        assert zf.getinfo("datos.json").date_time == (2027, 1, 2, 3, 4, 6)


def test_se_puede_montar_con_las_cuatro_partes_vacias() -> None:
    vacio = {c: {"formatVersion": 1, c: []} for c in dominio("partes").PARTES}

    with abrir(montar(vacio)) as zf:
        datos = json.loads(zf.read("datos.json"))
        assert datos["transacciones"] == [] and datos["recurrentes"] == []
        assert zf.read("transacciones.csv").decode("utf-8-sig").count("\n") == 1  # solo cabecera


@pytest.mark.parametrize(
    ("contexto", "parte"),
    [
        ("plantillas", {"formatVersion": True, "plantillas": []}),
        ("transacciones", {"formatVersion": 1, "transacciones": [], "extra": 1}),
        ("presupuestos", {"formatVersion": 2, "presupuestos": []}),
        ("recurrentes", {"formatVersion": 1}),
    ],
)
def test_una_parte_que_no_cumple_su_contrato_se_rechaza_y_dice_cual(
    contexto: str, parte: dict[str, Any]
) -> None:
    entrada = partes() | {contexto: parte}

    with pytest.raises(dominio("errores").ParteNoValida) as error:
        montar(entrada)

    assert error.value.contexto == contexto


def test_una_parte_que_falta_se_rechaza() -> None:
    entrada = {k: v for k, v in partes().items() if k != "recurrentes"}

    with pytest.raises(dominio("errores").ParteNoValida) as error:
        montar(entrada)

    assert error.value.contexto == "recurrentes"


# --- El CSV ---------------------------------------------------------------------------------


def test_el_csv_lleva_bom_cabecera_exacta_y_punto_y_coma() -> None:
    bruto: bytes = dominio("csv_transacciones").csv_de_transacciones([transaccion()])

    assert bruto.startswith(b"\xef\xbb\xbf")
    assert bruto.decode("utf-8-sig").splitlines()[0] == ";".join(CABECERA)


def test_un_gasto_sale_con_fecha_dd_mm_aaaa_importe_con_signo_y_categoria_en_espanol() -> None:
    filas = filas_del_csv([transaccion(importeCentimos=1250, nota="Cena", etiquetas=["a", "b"])])

    fila = filas[1]
    assert fila[0] == "03/12/2026"
    assert fila[1].upper() == "GASTO"
    assert fila[2] == "-12,50"
    assert fila[3] == "Restaurantes"
    assert fila[4].upper() == "TARJETA"
    assert fila[5].upper() == "VARIABLE"
    assert fila[6] == "Cena"
    assert "a" in fila[7] and "b" in fila[7]
    assert fila[8].upper() == "MANUAL"


def test_un_ingreso_sale_sin_signo_con_separador_de_millares_y_sin_naturaleza() -> None:
    fila = filas_del_csv([ingreso(importeCentimos=125000)])[1]

    assert fila[2] == "1.250,00"
    assert fila[3] == "Nómina"
    assert fila[5] == ""


def test_un_gasto_grande_lleva_signo_y_millares() -> None:
    assert filas_del_csv([transaccion(importeCentimos=125000)])[1][2] == "-1.250,00"


def test_los_centimos_sueltos_llevan_dos_cifras() -> None:
    assert filas_del_csv([transaccion(importeCentimos=5)])[1][2] == "-0,05"
    assert filas_del_csv([transaccion(importeCentimos=100_000_000)])[1][2] == "-1.000.000,00"


def test_sin_nota_el_concepto_queda_vacio() -> None:
    sin_nota = {k: v for k, v in transaccion().items() if k != "nota"}

    assert filas_del_csv([sin_nota])[1][6] == ""


def test_el_csv_respeta_las_tildes_y_los_separadores_dentro_del_texto() -> None:
    fila = filas_del_csv([transaccion(nota='Café; "con" leche\nsegunda línea')])[1]

    assert fila[6] == 'Café; "con" leche\nsegunda línea'


@pytest.mark.parametrize("concepto", ["=1+1", "+34600000000", "-5", "@SUMA(A1)", "\tX", "\rX"])
def test_un_concepto_que_empieza_como_una_formula_lleva_un_apostrofo_delante(concepto: str) -> None:
    fila = filas_del_csv([transaccion(nota=concepto)])[1]

    assert fila[6] == "'" + concepto


@pytest.mark.parametrize("concepto", ["Mercadona", "a=b", "5-3", "x+y", "'ya con apóstrofo"])
def test_un_concepto_normal_no_lleva_apostrofo(concepto: str) -> None:
    assert filas_del_csv([transaccion(nota=concepto)])[1][6] == concepto


def test_el_importe_negativo_no_se_confunde_con_una_formula() -> None:
    """El importe no es texto libre: `-12,50` sale tal cual, sin apóstrofo."""
    assert filas_del_csv([transaccion()])[1][2].startswith("-")


def test_las_filas_salen_en_el_mismo_orden_que_datos_json() -> None:
    filas = filas_del_csv(
        [
            transaccion(2, fecha="2026-12-05"),
            transaccion(1, fecha="2026-12-01"),
        ]
    )

    assert [f[0] for f in filas[1:]] == ["01/12/2026", "05/12/2026"]


# --- D10: la exportación sale completa (plan 18.2) --------------------------------------------


def datos_de(contenido: bytes) -> dict[str, Any]:
    with abrir(contenido) as zf:
        cargado: dict[str, Any] = json.loads(zf.read("datos.json"))
    return cargado


def con_lista(contexto: str, lista: list[Any]) -> dict[str, Any]:
    vacias = partes({c: [] for c in ("transacciones", "plantillas", "presupuestos", "recurrentes")})
    return vacias | {contexto: {"formatVersion": 1, contexto: lista}}


@pytest.mark.parametrize(
    ("contexto", "lista"),
    [
        ("transacciones", [transaccion(n) for n in range(1, 5002)]),
        ("plantillas", [plantilla(n) for n in range(1, 42)]),
        ("transacciones", [transaccion(1, importeCentimos=0)]),
        ("transacciones", [transaccion(1, nota="x" * 501)]),
        ("transacciones", [transaccion(1, campoRaro=1)]),
        ("recurrentes", [recurrente(1, ultimoMesGenerado="2099-01", fechaGenerada="2099-01-01")]),
        ("transacciones", [transaccion(1), transaccion(1)]),
        ("transacciones", [5, {"id": 3}]),
    ],
    ids=[
        "5.001 transacciones",
        "41 plantillas",
        "importe 0",
        "nota de 501",
        "campo desconocido",
        "mes futuro",
        "ids repetidos",
        "elementos raros",
    ],
)
def test_lo_que_no_valdria_al_importar_se_exporta_tal_cual(contexto: str, lista: list[Any]) -> None:
    datos = datos_de(montar(con_lista(contexto, lista)))

    assert len(datos[contexto]) == len(lista)


def test_el_orden_es_determinista_con_tipos_mezclados_y_sin_fecha() -> None:
    plantillas = [plantilla(1, orden="x"), plantilla(2, orden=2), {"sin": "orden"}, 7]
    transacciones = [{"id": "b"}, transaccion(1), 3, {"fecha": 5}]
    entrada = con_lista("plantillas", plantillas) | {
        "transacciones": {"formatVersion": 1, "transacciones": transacciones}
    }
    al_reves = con_lista("plantillas", plantillas[::-1]) | {
        "transacciones": {"formatVersion": 1, "transacciones": transacciones[::-1]}
    }

    assert montar(entrada) == montar(al_reves) == montar(entrada)
    assert datos_de(montar(entrada))["plantillas"][0] == plantilla(2, orden=2)


# --- D10: el CSV no falla por un elemento ------------------------------------------------------


def test_un_elemento_que_no_es_un_objeto_no_genera_fila() -> None:
    assert len(filas_del_csv([5, "x", None, transaccion()])) == 2  # cabecera y una fila


def test_un_campo_que_falta_o_de_otro_tipo_da_una_celda_vacia() -> None:
    fila = filas_del_csv([{"id": "a", "fecha": 3, "importeCentimos": "10", "tipo": "GASTO"}])[1]

    assert fila[0] == "" and fila[2] == "" and fila[3] == ""


def test_una_categoria_desconocida_se_protege_contra_formulas() -> None:
    fila = filas_del_csv([transaccion(categoria="=HOLA")])[1]

    assert fila[3] == "'=HOLA"


def test_un_importe_negativo_no_lleva_comilla() -> None:
    fila = filas_del_csv([ingreso(importeCentimos=-1250)])[1]

    assert fila[2] == "-12,50"
