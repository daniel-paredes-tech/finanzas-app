"""Fitness functions de responsabilidad única (ADR 0035): FF-06.

CLAUDE.md 3.1: "Un caso de uso = un archivo = una clase". En `aplicacion/`, como mucho una clase
con método `ejecutar` por archivo, y se llama como el archivo (`crear_plantilla.py` ->
`CrearPlantilla`). Los demás archivos solo definen puertos (`Protocol`), constantes o funciones.
"""

import ast

from tests.arquitectura.analisis import (
    BACKEND,
    CONTEXTOS,
    PLATAFORMA,
    archivos_python,
    problemas_de_excepciones,
    relativo,
)

# Archivos con más de un caso de uso o con uno mal nombrado, aceptados con su motivo.
EXCEPCIONES: dict[str, str] = {}


def nombre_de_clase(archivo: str) -> str:
    """`crear_plantilla` -> `CrearPlantilla`."""
    return "".join(parte.capitalize() for parte in archivo.split("_"))


def _es_protocolo(clase: ast.ClassDef) -> bool:
    return any(
        (isinstance(base, ast.Name) and base.id == "Protocol")
        or (isinstance(base, ast.Attribute) and base.attr == "Protocol")
        for base in clase.bases
    )


def casos_de_uso(codigo: str) -> list[str]:
    """Las clases (no puertos) de nivel superior con un método `ejecutar`."""
    return [
        nodo.name
        for nodo in ast.parse(codigo).body
        if isinstance(nodo, ast.ClassDef)
        and not _es_protocolo(nodo)
        and any(
            isinstance(miembro, ast.FunctionDef | ast.AsyncFunctionDef)
            and miembro.name == "ejecutar"
            for miembro in nodo.body
        )
    ]


def problemas_de_caso_de_uso(archivo: str, codigo: str) -> list[str]:
    """`archivo`: el nombre sin `.py`. Vacío si cumple la regla."""
    clases = casos_de_uso(codigo)
    if len(clases) > 1:
        return [f"{archivo}.py define {len(clases)} casos de uso: {', '.join(clases)}"]
    if clases and clases[0] != nombre_de_clase(archivo):
        return [f"{archivo}.py define {clases[0]}, debería llamarse {nombre_de_clase(archivo)}"]
    return []


def _archivos_de_aplicacion() -> list[tuple[str, str]]:
    carpetas = sorted(CONTEXTOS.glob("*/aplicacion")) + sorted(PLATAFORMA.glob("*/aplicacion"))
    return [
        (relativo(archivo), archivo.stem)
        for carpeta in carpetas
        for archivo in archivos_python(carpeta)
        if archivo.name != "__init__.py"
    ]


def test_cada_archivo_de_aplicacion_tiene_como_mucho_un_caso_de_uso_con_su_nombre() -> None:
    """FF-06 (CLAUDE.md 3.1): un caso de uso = un archivo = una clase, con el nombre del archivo."""
    archivos = _archivos_de_aplicacion()
    assert len(archivos) > 50
    problemas = []
    for ruta, stem in archivos:
        if ruta in EXCEPCIONES:
            continue
        codigo = (BACKEND / ruta).read_text(encoding="utf-8")
        problemas += [f"{ruta}: {p}" for p in problemas_de_caso_de_uso(stem, codigo)]

    assert problemas == []


def test_las_excepciones_de_los_casos_de_uso_citan_su_fuente_y_existen() -> None:
    assert problemas_de_excepciones(EXCEPCIONES) == []


def test_el_comprobador_detecta_dos_casos_de_uso_en_un_archivo() -> None:
    codigo = (
        "class Crear:\n    def ejecutar(self) -> None: ...\n"
        "class Editar:\n    def ejecutar(self) -> None: ...\n"
    )

    assert problemas_de_caso_de_uso("crear", codigo) == [
        "crear.py define 2 casos de uso: Crear, Editar"
    ]


def test_el_comprobador_detecta_una_clase_con_el_nombre_de_otro_archivo() -> None:
    codigo = "class CrearPlantilla:\n    def ejecutar(self) -> None: ...\n"

    assert problemas_de_caso_de_uso("editar_plantilla", codigo) == [
        "editar_plantilla.py define CrearPlantilla, debería llamarse EditarPlantilla"
    ]


def test_el_comprobador_admite_un_archivo_de_solo_puertos() -> None:
    codigo = (
        "from typing import Protocol\n"
        "class Repositorio(Protocol):\n    def ejecutar(self) -> None: ...\n"
        "class Otro(Protocol):\n    def guardar(self) -> None: ...\n"
    )

    assert problemas_de_caso_de_uso("repositorio", codigo) == []


def test_el_comprobador_admite_un_archivo_de_solo_constantes() -> None:
    codigo = 'PREFIJO = "LAPIDA#"\n\n\ndef es_lapida(clave: str) -> bool:\n    return True\n'

    assert problemas_de_caso_de_uso("lapidas", codigo) == []


def test_el_comprobador_admite_el_caso_de_uso_bien_nombrado() -> None:
    codigo = "class CrearPlantilla:\n    def ejecutar(self) -> None: ...\n"

    assert problemas_de_caso_de_uso("crear_plantilla", codigo) == []
