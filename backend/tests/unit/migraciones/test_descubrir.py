"""Tests de descubrir(): leer la carpeta de migraciones y cargar cada archivo."""

from pathlib import Path

import pytest

from migraciones.motor.descubrir import ArchivoDeMigracionInvalido, descubrir

VALIDA = (
    'DESCRIPCION = "{desc}"\n'
    "\n"
    "def subir(tabla):\n"  # la "tabla" de los tests es una lista: apunta que se ha ejecutado
    '    tabla.append("{desc}")\n'
)


def escribir(carpeta: Path, nombre: str, contenido: str) -> None:
    (carpeta / nombre).write_text(contenido, encoding="utf-8")


def test_carga_las_migraciones_en_orden_con_su_numero_y_descripcion(tmp_path: Path) -> None:
    escribir(tmp_path, "0002_segunda.py", VALIDA.format(desc="segunda"))
    escribir(tmp_path, "0001_primera.py", VALIDA.format(desc="primera"))

    archivos = descubrir(tmp_path)

    assert [(a.numero, a.descripcion) for a in archivos] == [(1, "primera"), (2, "segunda")]


def test_subir_es_la_funcion_del_archivo(tmp_path: Path) -> None:
    escribir(tmp_path, "0001_primera.py", VALIDA.format(desc="primera"))
    tabla_falsa: list[str] = []

    descubrir(tmp_path)[0].subir(tabla_falsa)

    assert tabla_falsa == ["primera"]


def test_ignora_los_archivos_que_no_empiezan_por_un_digito(tmp_path: Path) -> None:
    escribir(tmp_path, "__init__.py", "")
    escribir(tmp_path, "__main__.py", "")
    escribir(tmp_path, "ayudas.py", "")
    escribir(tmp_path, "notas.txt", "")
    escribir(tmp_path, "0001_primera.py", VALIDA.format(desc="primera"))

    assert [a.numero for a in descubrir(tmp_path)] == [1]


def test_una_carpeta_sin_migraciones_da_una_lista_vacia(tmp_path: Path) -> None:
    assert descubrir(tmp_path) == []


@pytest.mark.parametrize(
    "nombre",
    ["0002-guion.py", "2_corto.py", "00003_largo.py", "0004_Mayusculas.py", "0005_.py", "0006.py"],
)
def test_un_archivo_que_empieza_por_digito_con_mal_nombre_es_un_error(
    tmp_path: Path, nombre: str
) -> None:
    # Ignorarlo haría que una errata dejara una migración sin ejecutar, sin avisar.
    escribir(tmp_path, nombre, VALIDA.format(desc="x"))

    with pytest.raises(ArchivoDeMigracionInvalido, match=nombre):
        descubrir(tmp_path)


@pytest.mark.parametrize(
    "contenido",
    [
        "def subir(tabla: object) -> None:\n    pass\n",  # sin DESCRIPCION
        'DESCRIPCION = ""\n\ndef subir(tabla: object) -> None:\n    pass\n',  # vacía
        "DESCRIPCION = 1\n\ndef subir(tabla: object) -> None:\n    pass\n",  # no es texto
        'DESCRIPCION = "sin subir"\n',  # sin subir
        'DESCRIPCION = "x"\nsubir = 3\n',  # subir no es una función
    ],
)
def test_un_archivo_sin_descripcion_o_sin_subir_es_un_error(tmp_path: Path, contenido: str) -> None:
    escribir(tmp_path, "0001_primera.py", contenido)

    with pytest.raises(ArchivoDeMigracionInvalido, match="0001_primera.py"):
        descubrir(tmp_path)
