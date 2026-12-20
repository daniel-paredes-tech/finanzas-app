"""Fitness function de tamaño y complejidad (ADR 0035): FF-07.

CLAUDE.md 3.1: "el handler solo traduce". Dos indicadores, con trinquete (ADR 0035, punto 6):
- Tamaño: ningún archivo de `entrada/` pasa de 300 líneas (el máximo actual es 293).
- Complejidad ciclomática (la misma medida que la regla C901 de ruff): ninguna función pasa de
  10. Las que ya pasan hoy están en `TRINQUETE` con su valor actual: pueden bajar, nunca subir, y
  una entrada cuyo valor ya ha bajado hace fallar el test hasta que se actualice.

Sin tocar `backend/pyproject.toml`: cuando el usuario apruebe `"C90"` en ruff, el umbral será el
mismo `UMBRAL`.
"""

import ast
from pathlib import Path

from tests.arquitectura.analisis import (
    CONTEXTOS,
    PLATAFORMA,
    archivos_python,
    codigo_de_produccion,
    lineas_de,
    relativo,
)

TOPE_DE_LINEAS_EN_ENTRADA = 300
UMBRAL = 10

# "ruta::función" -> complejidad actual (medida el 17/12/2026). Solo puede bajar.
TRINQUETE: dict[str, int] = {
    "contextos/importacion/entrada/eventos_de_transaccion.py::leer_cambio": 11,
    "contextos/informes/entrada/api.py::crear_app": 12,
    "contextos/plantillas/entrada/api.py::crear_app": 14,
    "contextos/presupuestos/entrada/api.py::crear_app": 13,
    "contextos/recurrentes/entrada/api.py::crear_app": 14,
    "contextos/tickets/dominio/ticket.py::Ticket.__post_init__": 11,
    "contextos/tickets/entrada/api.py::crear_app": 12,
    "contextos/transacciones/entrada/api.py::crear_app": 15,
    "contextos/transacciones/entrada/evento_solicitud.py::leer_solicitud": 11,
}


def complejidad(sentencias: list[ast.stmt]) -> int:
    """Complejidad de un bloque, como la cuenta ruff (mccabe): +1 por cada `if`/`elif`, bucle,
    cláusula `except`, `else` de un bucle o `try`, `case` de un `match` y función anidada."""
    total = 0
    for sentencia in sentencias:
        total += _de_sentencia(sentencia)
    return total


def _de_sentencia(nodo: ast.stmt) -> int:
    if isinstance(nodo, ast.If):
        # `elif` es un `If` dentro de `orelse`: se cuenta al recorrerlo.
        return 1 + complejidad(nodo.body) + complejidad(nodo.orelse)
    if isinstance(nodo, ast.For | ast.AsyncFor | ast.While):
        return 1 + complejidad(nodo.body) + complejidad(nodo.orelse)
    if isinstance(nodo, ast.Try):
        extra = 1 if nodo.orelse else 0
        return (
            complejidad(nodo.body)
            + extra
            + complejidad(nodo.orelse)
            + complejidad(nodo.finalbody)
            + sum(1 + complejidad(manejador.body) for manejador in nodo.handlers)
        )
    if isinstance(nodo, ast.With | ast.AsyncWith):
        return complejidad(nodo.body)
    if isinstance(nodo, ast.Match):
        return sum(1 + complejidad(caso.body) for caso in nodo.cases)
    if isinstance(nodo, ast.FunctionDef | ast.AsyncFunctionDef):
        return 1 + complejidad(nodo.body)
    if isinstance(nodo, ast.ClassDef):
        return complejidad(nodo.body)
    return 0


def complejidades(codigo: str) -> dict[str, int]:
    """Complejidad de cada función de nivel superior y de cada método (`Clase.metodo`). Las
    funciones anidadas suman a la que las contiene, como en ruff."""
    resultado: dict[str, int] = {}
    for nodo in ast.parse(codigo).body:
        if isinstance(nodo, ast.FunctionDef | ast.AsyncFunctionDef):
            resultado[nodo.name] = 1 + complejidad(nodo.body)
        elif isinstance(nodo, ast.ClassDef):
            for miembro in nodo.body:
                if isinstance(miembro, ast.FunctionDef | ast.AsyncFunctionDef):
                    resultado[f"{nodo.name}.{miembro.name}"] = 1 + complejidad(miembro.body)
    return resultado


def medir_todo() -> dict[str, int]:
    medidas: dict[str, int] = {}
    for archivo in codigo_de_produccion():
        for funcion, valor in complejidades(archivo.read_text(encoding="utf-8")).items():
            medidas[f"{relativo(archivo)}::{funcion}"] = valor
    return medidas


def problemas_de_complejidad(
    medidas: dict[str, int], trinquete: dict[str, int], umbral: int = UMBRAL
) -> list[str]:
    problemas = []
    for clave, valor in sorted(medidas.items()):
        permitido = trinquete.get(clave, umbral)
        if valor > permitido:
            problemas.append(f"{clave}: complejidad {valor}, el máximo permitido es {permitido}")
    for clave, tope in sorted(trinquete.items()):
        actual = medidas.get(clave)
        if actual is None:
            problemas.append(f"{clave}: está en el trinquete pero la función ya no existe")
        elif actual <= umbral:
            problemas.append(f"{clave}: ya cumple (complejidad {actual}); quítala del trinquete")
        elif actual < tope:
            problemas.append(f"{clave}: ha bajado a {actual}; baja el trinquete (estaba en {tope})")
    return problemas


def test_ninguna_funcion_supera_el_umbral_de_complejidad() -> None:
    """FF-07 (CLAUDE.md 3.1): complejidad ciclomática de cada función, con trinquete."""
    medidas = medir_todo()
    assert len(medidas) > 300

    problemas = problemas_de_complejidad(medidas, TRINQUETE)
    assert not problemas, "\n".join(problemas)


def test_los_archivos_de_entrada_no_pasan_del_tope_de_lineas() -> None:
    """FF-07: un archivo de `entrada/` enorme suele tener lógica de negocio."""
    entradas = sorted(CONTEXTOS.glob("*/entrada")) + sorted(PLATAFORMA.glob("*/entrada"))
    archivos = [archivo for carpeta in entradas for archivo in archivos_python(carpeta)]

    assert len(entradas) >= 10
    assert archivos_demasiado_largos(archivos) == []


def _nombre(archivo: Path) -> str:
    try:
        return relativo(archivo)
    except ValueError:
        return archivo.name  # fuera del repositorio (un archivo temporal de un test)


def archivos_demasiado_largos(
    archivos: list[Path], tope: int = TOPE_DE_LINEAS_EN_ENTRADA
) -> list[str]:
    """Descripción de cada archivo que pasa de `tope` líneas (el tope mismo se permite)."""
    return [
        f"{_nombre(archivo)}: {lineas_de(archivo)} líneas"
        for archivo in archivos
        if lineas_de(archivo) > tope
    ]


# --- El comprobador ------------------------------------------------------------------------


def _medir(codigo: str) -> dict[str, int]:
    return complejidades(codigo)


def test_una_funcion_sin_ramas_vale_1() -> None:
    assert _medir("def f() -> int:\n    return 1\n") == {"f": 1}


def test_if_elif_for_while_y_except_suman_uno_cada_uno() -> None:
    codigo = (
        "def f(x):\n"
        "    if x == 1:\n"  # +1
        "        return 1\n"
        "    elif x == 2:\n"  # +1
        "        return 2\n"
        "    else:\n"
        "        pass\n"
        "    for _ in x:\n"  # +1
        "        pass\n"
        "    while x:\n"  # +1
        "        break\n"
        "    try:\n"
        "        pass\n"
        "    except ValueError:\n"  # +1
        "        pass\n"
        "    except KeyError:\n"  # +1
        "        pass\n"
    )

    assert _medir(codigo) == {"f": 7}


def test_las_condiciones_booleanas_y_las_comprensiones_no_suman() -> None:
    codigo = "def f(a, b):\n    return [x for x in a if x and b or a]\n"

    assert _medir(codigo) == {"f": 1}


def test_una_funcion_anidada_suma_a_la_que_la_contiene() -> None:
    codigo = (
        "def crear_app():\n"
        "    def a():\n"  # +1
        "        if 1:\n"  # +1
        "            pass\n"
        "    def b():\n"  # +1
        "        pass\n"
    )

    assert _medir(codigo) == {"crear_app": 4}


def test_los_metodos_se_miden_con_el_nombre_de_su_clase() -> None:
    codigo = "class C:\n    def m(self, x):\n        if x:\n            pass\n"

    assert _medir(codigo) == {"C.m": 2}


def test_el_trinquete_detecta_lo_que_sube_lo_que_baja_y_lo_que_desaparece() -> None:
    medidas = {"a.py::f": 12, "a.py::g": 14, "a.py::h": 11, "a.py::ok": 3}
    trinquete = {"a.py::g": 14, "a.py::h": 12, "a.py::muerta": 15, "a.py::ok": 12}

    problemas = problemas_de_complejidad(medidas, trinquete)

    assert problemas == [
        "a.py::f: complejidad 12, el máximo permitido es 10",
        "a.py::h: ha bajado a 11; baja el trinquete (estaba en 12)",
        "a.py::muerta: está en el trinquete pero la función ya no existe",
        "a.py::ok: ya cumple (complejidad 3); quítala del trinquete",
    ]


def test_un_archivo_de_301_lineas_supera_el_tope_y_uno_de_300_no(tmp_path: Path) -> None:
    largo = tmp_path / "largo.py"
    largo.write_text("x = 1\n" * 301, encoding="utf-8")
    justo = tmp_path / "justo.py"
    justo.write_text("x = 1\n" * 300, encoding="utf-8")

    problemas = archivos_demasiado_largos([largo])

    assert len(problemas) == 1 and "301 líneas" in problemas[0]
    assert archivos_demasiado_largos([justo]) == []
    assert len(archivos_demasiado_largos([largo, justo])) == 1


def test_el_trinquete_deja_pasar_una_funcion_que_no_sube() -> None:
    assert problemas_de_complejidad({"a.py::g": 14}, {"a.py::g": 14}) == []
