"""Las versiones de Python y Node salen del repositorio y los dos bloqueos son equivalentes.

Mejora 02 (ADR 0032, puntos 9 y 10, y plan 3.8): `backend/.python-version` y `frontend/.nvmrc`
los leen los workflows, y `backend/pylock.linux.toml` (artefacto de `bloqueo-linux.yml`) debe fijar
lo mismo que `backend/pylock.toml` (macOS), con hashes y sin ruedas de macOS.
"""

import json
import re
import tomllib
from pathlib import Path
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[3]

# Dependencias que solo existen en una plataforma (nombre normalizado). Empiezan vacías: añadir
# aquí una exige explicar en un comentario por qué no hay equivalente en la otra plataforma.
SOLO_MACOS: set[str] = set()
SOLO_LINUX: set[str] = set()

RUEDA_ACEPTABLE = re.compile(r"-none-any\.whl$|-manylinux[^-]*x86_64[^-]*\.whl$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------
def leer_texto(ruta: str) -> str:
    archivo = RAIZ / ruta
    if not archivo.is_file():
        pytest.fail(f"Falta {ruta}")
    return archivo.read_text(encoding="utf-8")


def leer_toml(ruta: str) -> dict[str, Any]:
    try:
        return tomllib.loads(leer_texto(ruta))
    except tomllib.TOMLDecodeError as error:
        pytest.fail(f"{ruta} no es TOML válido: {error}")


# ---------------------------------------------------------------------------
# Python
# ---------------------------------------------------------------------------
def errores_python(version: str, makefile: str, pyproject: dict[str, Any]) -> list[str]:
    errores = []
    if not re.fullmatch(r"\d+\.\d+", version):
        errores.append(f".python-version debe ser MAYOR.MENOR (3.13), no {version!r}")
    en_makefile = re.search(r"^PYTHON\s*\?=\s*python(\d+\.\d+)\s*$", makefile, re.MULTILINE)
    if not en_makefile or en_makefile.group(1) != version:
        errores.append(f"el Makefile debe llevar `PYTHON ?= python{version}`")
    requires = pyproject.get("project", {}).get("requires-python", "")
    if requires != f">={version}":
        errores.append(f"requires-python debe ser >={version}, es {requires!r}")
    ruff = pyproject.get("tool", {}).get("ruff", {}).get("target-version")
    if ruff != "py" + version.replace(".", ""):
        errores.append(f"ruff target-version debe ser py{version.replace('.', '')}, es {ruff!r}")
    mypy = pyproject.get("tool", {}).get("mypy", {}).get("python_version")
    if mypy != version:
        errores.append(f"mypy python_version debe ser {version}, es {mypy!r}")
    return errores


PYPROJECT_BASE: dict[str, Any] = {
    "project": {"requires-python": ">=3.13"},
    "tool": {"ruff": {"target-version": "py313"}, "mypy": {"python_version": "3.13"}},
}
MAKEFILE_BASE = "PYTHON  ?= python3.13\nBACKEND := backend\n"


def pyproject_con(ruta: list[str], valor: str) -> dict[str, Any]:
    copia: dict[str, Any] = json.loads(json.dumps(PYPROJECT_BASE))
    destino = copia
    for clave in ruta[:-1]:
        destino = destino[clave]
    destino[ruta[-1]] = valor
    return copia


def test_python_version_y_sus_coincidencias() -> None:
    version = leer_texto("backend/.python-version").strip()
    assert version == "3.13", f"backend/.python-version debe ser 3.13, es {version!r}"
    errores = errores_python(version, leer_texto("Makefile"), leer_toml("backend/pyproject.toml"))
    assert not errores, "\n".join(errores)


def test_el_ejemplo_valido_de_python_pasa() -> None:
    assert errores_python("3.13", MAKEFILE_BASE, PYPROJECT_BASE) == []


@pytest.mark.parametrize(
    ("version", "makefile", "pyproject"),
    [
        pytest.param("3.13", "PYTHON  ?= python3.12\n", PYPROJECT_BASE, id="Makefile distinto"),
        pytest.param("3.13", "PYTHON := python3.13\n", PYPROJECT_BASE, id="Makefile sin ?="),
        pytest.param("3.12", MAKEFILE_BASE, PYPROJECT_BASE, id=".python-version distinto"),
        pytest.param("3.13.1", MAKEFILE_BASE, PYPROJECT_BASE, id="versión con parche"),
        pytest.param("3", MAKEFILE_BASE, PYPROJECT_BASE, id="solo la mayor"),
        pytest.param(
            "3.13",
            MAKEFILE_BASE,
            pyproject_con(["project", "requires-python"], ">=3.12"),
            id="requires-python distinto",
        ),
        pytest.param(
            "3.13",
            MAKEFILE_BASE,
            pyproject_con(["tool", "ruff", "target-version"], "py312"),
            id="ruff distinto",
        ),
        pytest.param(
            "3.13",
            MAKEFILE_BASE,
            pyproject_con(["tool", "mypy", "python_version"], "3.12"),
            id="mypy distinto",
        ),
    ],
)
def test_las_versiones_de_python_que_no_coinciden_se_detectan(
    version: str, makefile: str, pyproject: dict[str, Any]
) -> None:
    assert errores_python(version, makefile, pyproject)


# ---------------------------------------------------------------------------
# Node
# ---------------------------------------------------------------------------
def errores_node(nvmrc: str, engines: str) -> list[str]:
    errores = []
    version = nvmrc.strip()
    if not re.fullmatch(r"\d+", version):
        errores.append(f".nvmrc debe ser solo la versión mayor (un entero), no {nvmrc!r}")
        return errores
    minimo = re.fullmatch(r">=\s*(\d+)", engines.strip())
    if not minimo:
        errores.append(f"engines.node debe tener la forma >=N, es {engines!r}")
    elif int(version) < int(minimo.group(1)):
        errores.append(f".nvmrc ({version}) no cumple engines.node ({engines})")
    return errores


def test_nvmrc_es_la_version_mayor_y_cumple_engines() -> None:
    nvmrc = leer_texto("frontend/.nvmrc")
    engines = json.loads(leer_texto("frontend/package.json"))["engines"]["node"]
    errores = errores_node(nvmrc, engines)
    assert not errores, "\n".join(errores)


def test_el_ejemplo_valido_de_node_pasa() -> None:
    assert errores_node("24\n", ">=24") == []
    assert errores_node("26", ">=24") == []


@pytest.mark.parametrize(
    ("nvmrc", "engines"),
    [
        pytest.param("v24", ">=24", id="con v"),
        pytest.param("24.0.0", ">=24", id="con menor y parche"),
        pytest.param("24.1", ">=24", id="con menor"),
        pytest.param("lts/*", ">=24", id="alias lts"),
        pytest.param("node", ">=24", id="alias node"),
        pytest.param("", ">=24", id="vacío"),
        pytest.param("24 25", ">=24", id="dos versiones"),
        pytest.param("23", ">=24", id="por debajo de engines"),
        pytest.param("24", ">=24 <25", id="engines con otra forma"),
    ],
)
def test_un_nvmrc_incorrecto_se_detecta(nvmrc: str, engines: str) -> None:
    assert errores_node(nvmrc, engines)


# ---------------------------------------------------------------------------
# Paridad de los bloqueos de Python
# ---------------------------------------------------------------------------
def normalizar(nombre: str) -> str:
    return re.sub(r"[-_.]+", "-", nombre).lower()


def paquetes_de(bloqueo: dict[str, Any]) -> dict[str, str]:
    return {normalizar(p["name"]): p["version"] for p in bloqueo.get("packages", [])}


def errores_paridad(
    macos: dict[str, Any], linux: dict[str, Any], solo_macos: set[str], solo_linux: set[str]
) -> list[str]:
    errores = []
    en_macos = paquetes_de(macos)
    en_linux = paquetes_de(linux)
    for nombre in sorted(set(en_macos) - set(en_linux) - solo_macos):
        errores.append(f"{nombre} {en_macos[nombre]} está en pylock.toml y no en pylock.linux.toml")
    for nombre in sorted(set(en_linux) - set(en_macos) - solo_linux):
        errores.append(f"{nombre} {en_linux[nombre]} está en pylock.linux.toml y no en pylock.toml")
    for nombre in sorted(set(en_macos) & set(en_linux)):
        if en_macos[nombre] != en_linux[nombre]:
            errores.append(
                f"{nombre}: pylock.toml fija {en_macos[nombre]} y pylock.linux.toml "
                f"{en_linux[nombre]}"
            )
    return errores


def errores_ruedas(bloqueo: dict[str, Any]) -> list[str]:
    errores = []
    for paquete in bloqueo.get("packages", []):
        nombre = f"{paquete['name']} {paquete['version']}"
        ruedas = paquete.get("wheels") or []
        for rueda in ruedas:
            if "macosx" in rueda["name"]:
                errores.append(f"{nombre}: rueda de macOS {rueda['name']}")
            if not SHA256.match((rueda.get("hashes") or {}).get("sha256", "")):
                errores.append(f"{nombre}: la rueda {rueda['name']} no tiene sha256 válido")
        if not any(RUEDA_ACEPTABLE.search(rueda["name"]) for rueda in ruedas):
            errores.append(f"{nombre}: sin rueda py3-none-any ni manylinux x86_64")
    return errores


def hashes_por_archivo(bloqueo: dict[str, Any]) -> dict[str, str]:
    return {
        rueda["name"]: (rueda.get("hashes") or {}).get("sha256", "")
        for paquete in bloqueo.get("packages", [])
        for rueda in paquete.get("wheels") or []
    }


def archivos_comunes(macos: dict[str, Any], linux: dict[str, Any]) -> list[str]:
    return sorted(set(hashes_por_archivo(macos)) & set(hashes_por_archivo(linux)))


def errores_hashes(macos: dict[str, Any], linux: dict[str, Any]) -> list[str]:
    """Una rueda con el mismo nombre de archivo en los dos bloqueos debe tener el mismo sha256."""
    en_macos = hashes_por_archivo(macos)
    en_linux = hashes_por_archivo(linux)
    return [
        f"{archivo}: pylock.toml fija sha256 {en_macos[archivo]} y pylock.linux.toml "
        f"{en_linux[archivo]}"
        for archivo in archivos_comunes(macos, linux)
        if en_macos[archivo] != en_linux[archivo]
    ]


def rueda(nombre: str, sha: str = "a" * 64) -> dict[str, Any]:
    return {"name": nombre, "hashes": {"sha256": sha}}


def bloqueo(*paquetes: tuple[str, str, list[dict[str, Any]]]) -> dict[str, Any]:
    return {
        "lock-version": "1.0",
        "packages": [{"name": n, "version": v, "wheels": r} for n, v, r in paquetes],
    }


UNIVERSAL = rueda("x-1.0-py3-none-any.whl")
MACOS = bloqueo(("pytest", "9.2.0", [UNIVERSAL]), ("Moto_Aws", "5.2.6", [UNIVERSAL]))
LINUX = bloqueo(("pytest", "9.2.0", [UNIVERSAL]), ("moto-aws", "5.2.6", [UNIVERSAL]))


def test_pylock_linux_existe_y_fija_lo_mismo_que_pylock() -> None:
    macos = leer_toml("backend/pylock.toml")
    linux = leer_toml("backend/pylock.linux.toml")
    errores = errores_paridad(macos, linux, SOLO_MACOS, SOLO_LINUX)
    assert not errores, (
        "pylock.linux.toml y pylock.toml deben fijar los mismos paquetes y versiones "
        "(regenerar con bloqueo-linux.yml):\n" + "\n".join(errores)
    )


def test_las_ruedas_comunes_tienen_el_mismo_hash_en_los_dos_bloqueos() -> None:
    macos = leer_toml("backend/pylock.toml")
    linux = leer_toml("backend/pylock.linux.toml")
    comunes = archivos_comunes(macos, linux)
    assert comunes, "ninguna rueda con el mismo nombre en los dos bloqueos: nada que comparar"
    errores = errores_hashes(macos, linux)
    assert not errores, (
        "una misma rueda no puede tener dos hashes (regenerar con bloqueo-linux.yml):\n"
        + "\n".join(errores)
    )


def test_pylock_linux_tiene_ruedas_de_linux_con_hash_y_ninguna_de_macos() -> None:
    errores = errores_ruedas(leer_toml("backend/pylock.linux.toml"))
    assert not errores, "\n".join(errores)


def test_los_ejemplos_validos_de_los_bloqueos_pasan() -> None:
    assert errores_paridad(MACOS, LINUX, set(), set()) == []
    assert errores_ruedas(LINUX) == []
    manylinux = rueda("n-2.0-cp313-cp313-manylinux_2_17_x86_64.manylinux2014_x86_64.whl")
    assert errores_ruedas(bloqueo(("numpy", "2.0.0", [manylinux]))) == []
    universal_py2 = rueda("a-1.0-py2.py3-none-any.whl")
    assert errores_ruedas(bloqueo(("aws-xray-sdk", "2.16.0", [universal_py2]))) == []


@pytest.mark.parametrize(
    ("linux", "solo_macos", "solo_linux"),
    [
        pytest.param(bloqueo(("pytest", "9.2.0", [UNIVERSAL])), set(), set(), id="falta uno"),
        pytest.param(
            bloqueo(("pytest", "9.1.0", [UNIVERSAL]), ("moto-aws", "5.2.6", [UNIVERSAL])),
            set(),
            set(),
            id="versión distinta",
        ),
        pytest.param(
            bloqueo(
                ("pytest", "9.2.0", [UNIVERSAL]),
                ("moto-aws", "5.2.6", [UNIVERSAL]),
                ("extra", "1.0", [UNIVERSAL]),
            ),
            set(),
            set(),
            id="paquete de más",
        ),
        pytest.param(
            bloqueo(("pytest", "9.2.0", [UNIVERSAL])),
            {"otro"},
            set(),
            id="excepción que no corresponde",
        ),
    ],
)
def test_la_paridad_detecta_las_diferencias(
    linux: dict[str, Any], solo_macos: set[str], solo_linux: set[str]
) -> None:
    assert errores_paridad(MACOS, linux, solo_macos, solo_linux)


def test_los_hashes_iguales_de_una_rueda_comun_pasan() -> None:
    assert errores_hashes(MACOS, LINUX) == []
    # Ruedas de cada plataforma (nombres distintos) con hashes distintos: no son la misma rueda.
    solo_macos = bloqueo(("x", "1.0", [rueda("x-1.0-cp313-macosx_11_0_arm64.whl", "b" * 64)]))
    solo_linux = bloqueo(("x", "1.0", [rueda("x-1.0-cp313-manylinux_2_17_x86_64.whl", "c" * 64)]))
    assert errores_hashes(solo_macos, solo_linux) == []


def test_el_mismo_archivo_con_otro_hash_se_detecta() -> None:
    en_macos = bloqueo(
        ("pytest", "9.2.0", [rueda("pytest-9.2.0-py3-none-any.whl", "a" * 64)]),
        ("attrs", "26.1.0", [rueda("attrs-26.1.0-py3-none-any.whl", "d" * 64)]),
    )
    otro_hash = bloqueo(
        ("pytest", "9.2.0", [rueda("pytest-9.2.0-py3-none-any.whl", "b" * 64)]),
        ("attrs", "26.1.0", [rueda("attrs-26.1.0-py3-none-any.whl", "d" * 64)]),
    )
    errores = errores_hashes(en_macos, otro_hash)
    assert len(errores) == 1, "debe detectar solo la rueda cuyo hash cambia"
    assert "pytest-9.2.0-py3-none-any.whl" in errores[0]


def test_las_excepciones_explicitas_se_respetan() -> None:
    sin_moto = bloqueo(("pytest", "9.2.0", [UNIVERSAL]))
    assert errores_paridad(MACOS, sin_moto, {"moto-aws"}, set()) == []
    con_extra = bloqueo(
        ("pytest", "9.2.0", [UNIVERSAL]),
        ("moto-aws", "5.2.6", [UNIVERSAL]),
        ("uvloop", "1", [UNIVERSAL]),
    )
    assert errores_paridad(MACOS, con_extra, set(), {"uvloop"}) == []


def test_los_nombres_se_comparan_normalizados() -> None:
    assert normalizar("Moto_Aws") == normalizar("moto-aws") == normalizar("moto.aws")


@pytest.mark.parametrize(
    "paquete",
    [
        pytest.param(
            ("ast-serialize", "0.13.1", [rueda("a-0.13.1-cp39-abi3-macosx_11_0_arm64.whl")]),
            id="solo rueda de macOS",
        ),
        pytest.param(
            ("x", "1.0", [UNIVERSAL, rueda("x-1.0-cp313-cp313-macosx_11_0_arm64.whl")]),
            id="una de macOS entre otras",
        ),
        pytest.param(
            ("x", "1.0", [rueda("x-1.0-cp313-cp313-manylinux_2_17_aarch64.whl")]),
            id="solo aarch64",
        ),
        pytest.param(("x", "1.0", []), id="sin ruedas"),
        pytest.param(("x", "1.0", [rueda("x-1.0-py3-none-any.whl", "abc")]), id="sha256 corto"),
        pytest.param(
            ("x", "1.0", [{"name": "x-1.0-py3-none-any.whl", "hashes": {}}]), id="sin sha256"
        ),
        pytest.param(
            ("x", "1.0", [rueda("x-1.0-py3-none-any.whl", "A" * 64)]), id="sha256 en mayúsculas"
        ),
    ],
)
def test_las_ruedas_invalidas_se_detectan(paquete: tuple[str, str, list[dict[str, Any]]]) -> None:
    assert errores_ruedas(bloqueo(paquete))
