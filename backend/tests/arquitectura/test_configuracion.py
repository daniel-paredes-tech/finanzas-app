"""Fitness functions de configuración (ADR 0035): FF-04 y FF-05.

- FF-04: `os.environ` y `os.getenv` solo se leen en `entrada/` (CLAUDE.md 3.3: configuración por
  variables de entorno, en un único sitio).
- FF-05: ninguna constante de texto del código lleva un valor de infraestructura (ARN, región,
  ID de cuenta, nombres de tabla, bus o bucket). Los comentarios y los docstrings no cuentan.
"""

import ast
import re

from tests.arquitectura.analisis import (
    codigo_de_produccion,
    problemas_de_excepciones,
    relativo,
)

# --- FF-04 ---------------------------------------------------------------------------------

# Rutas fuera de `entrada/` que pueden leer el entorno, con su motivo (un ADR o "Pendiente").
EXCEPCIONES_ENTORNO = {
    "migraciones/__main__.py": "entrada del script de migraciones: es su 'handler' (ADR 0006)",
    "migraciones/reconciliar_informes/__main__.py": (
        "entrada del script de reconciliación de informes (ADR 0006 y ADR 0017)"
    ),
}


def lineas_con_entorno(codigo: str) -> list[int]:
    """Líneas que leen `os.environ`, `os.getenv` o importan `environ` o `getenv` de `os`."""
    nodos = list(ast.walk(ast.parse(codigo)))
    lineas = [
        nodo.lineno
        for nodo in nodos
        if isinstance(nodo, ast.Attribute)
        and isinstance(nodo.value, ast.Name)
        and nodo.value.id == "os"
        and nodo.attr in {"environ", "getenv"}
    ]
    lineas += [
        nodo.lineno
        for nodo in nodos
        if isinstance(nodo, ast.ImportFrom)
        and nodo.module == "os"
        and any(alias.name in {"environ", "getenv"} for alias in nodo.names)
    ]
    return sorted(lineas)


def test_el_entorno_solo_se_lee_en_entrada() -> None:
    """FF-04 (CLAUDE.md 3.3): `os.environ` y `os.getenv` solo en `entrada/` y en las excepciones."""
    infracciones = []
    for archivo in codigo_de_produccion():
        ruta = relativo(archivo)
        if "entrada" in ruta.split("/") or ruta in EXCEPCIONES_ENTORNO:
            continue
        infracciones += [
            f"{ruta}:{linea} lee el entorno fuera de entrada/"
            for linea in lineas_con_entorno(archivo.read_text(encoding="utf-8"))
        ]

    assert infracciones == []


def test_las_excepciones_del_entorno_citan_su_fuente_y_existen() -> None:
    assert problemas_de_excepciones(EXCEPCIONES_ENTORNO) == []


def test_el_comprobador_del_entorno_detecta_las_cuatro_formas() -> None:
    codigo = (
        "import os\n"
        "a = os.environ['X']\n"
        "b = os.environ.get('X')\n"
        "c = os.getenv('X')\n"
        "from os import environ\n"
        "from os import getenv as g\n"
    )

    assert lineas_con_entorno(codigo) == [2, 3, 4, 5, 6]


def test_el_comprobador_del_entorno_ignora_el_texto() -> None:
    codigo = '"""Lee os.environ y os.getenv."""\n# os.environ\nx = "os.environ"\nimport os\n'

    assert lineas_con_entorno(codigo) == []


# --- FF-05 ---------------------------------------------------------------------------------

PROHIBIDO_EN_TEXTO = re.compile(
    r"arn:aws|amazonaws\.com|eu-south-2|(?<!\d)\d{12}(?!\d)"
    r"|finanzas-(datos|eventos|idempotencia|importaciones|tickets|web)"
)


def _docstrings(arbol: ast.AST) -> set[int]:
    """`id` de los nodos `Constant` que son docstrings o expresiones de texto sueltas."""
    return {
        id(nodo.value)
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Expr)
        and isinstance(nodo.value, ast.Constant)
        and isinstance(nodo.value.value, str)
    }


def valores_de_infraestructura(codigo: str) -> list[tuple[int, str]]:
    """(línea, texto) de las constantes de texto con un valor de infraestructura."""
    arbol = ast.parse(codigo)
    docstrings = _docstrings(arbol)
    encontrados: list[tuple[int, str]] = []
    for nodo in ast.walk(arbol):
        if isinstance(nodo, ast.Constant) and id(nodo) not in docstrings:
            if isinstance(nodo.value, str) and PROHIBIDO_EN_TEXTO.search(nodo.value):
                encontrados.append((nodo.lineno, nodo.value[:60]))
            elif (
                isinstance(nodo.value, int)
                and not isinstance(nodo.value, bool)
                and len(str(nodo.value)) == 12
            ):
                encontrados.append((nodo.lineno, str(nodo.value)))
    return sorted(encontrados)


# Archivos que nombran una tabla en un MENSAJE para la persona, no como configuración.
EXCEPCIONES_TEXTO = {
    "plataforma/borrado/entrada/cli.py": (
        "mensajes del script de borrado que nombran la tabla al informar de lo borrado (ADR 0027)"
    ),
}


def test_ninguna_constante_lleva_valores_de_infraestructura() -> None:
    """FF-05 (CLAUDE.md 3.3): nada de ARN, región, cuenta, tabla, bus o bucket escritos."""
    infracciones = [
        f"{relativo(archivo)}:{linea}: {texto!r}"
        for archivo in codigo_de_produccion()
        if relativo(archivo) not in EXCEPCIONES_TEXTO
        for linea, texto in valores_de_infraestructura(archivo.read_text(encoding="utf-8"))
    ]

    assert infracciones == []


def test_las_excepciones_de_texto_citan_su_fuente_y_existen() -> None:
    assert problemas_de_excepciones(EXCEPCIONES_TEXTO) == []


def test_el_comprobador_de_infraestructura_detecta_tabla_arn_y_region() -> None:
    codigo = (
        'TABLA = "finanzas-datos"\n'
        'ARN = "arn:aws:dynamodb:xx:table/t"\n'
        'REGION = "eu-south-2"\n'
        'URL = "https://x.s3.amazonaws.com"\n'
        'CUENTA = "211107604348"\n'
        "OTRA = 211107604348\n"
        'BUS = "finanzas-eventos"\n'
    )

    assert [linea for linea, _ in valores_de_infraestructura(codigo)] == [1, 2, 3, 4, 5, 6, 7]


def test_el_comprobador_de_infraestructura_ignora_comentarios_y_docstrings() -> None:
    codigo = (
        '"""La tabla finanzas-datos en eu-south-2."""\n'
        "# arn:aws:dynamodb:eu-south-2:211107604348:table/finanzas-datos\n"
        "def f() -> None:\n"
        '    """Escribe en finanzas-eventos."""\n'
        '    prefijo = "finanzas-"\n'
        '    numero = "1234567890123"\n'  # 13 cifras: no es una cuenta
        "    pequeno = 123456\n"
    )

    assert valores_de_infraestructura(codigo) == []
