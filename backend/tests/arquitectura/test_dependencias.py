"""Fitness functions de dependencias (ADR 0035): FF-01b y FF-02.

- FF-01b: cada servicio de AWS con tipos (`boto3-stubs[...]`) tiene su línea en `banned-api`
  (ADR 0001; estado.md, "Pendiente"). Sin ella, `dominio/` podría importar sus tipos.
- FF-02: dirección de las dependencias dentro de cada contexto y de cada pieza de `plataforma/`
  (CLAUDE.md 3.2, ADR 0001). ruff solo prohíbe AWS; esto prohíbe subir de capa.
"""

import re
import tomllib
from typing import Any

from tests.arquitectura.analisis import (
    BACKEND,
    archivos_python,
    capa_de,
    modulos_importados,
    piezas_hexagonales,
    relativo,
)

# --- FF-01b --------------------------------------------------------------------------------


def extras_de_boto3_stubs(dependencias: list[str]) -> list[str]:
    """Los servicios de `boto3-stubs[a,b,c]==x.y.z`."""
    for dependencia in dependencias:
        encontrado = re.match(r"boto3-stubs\[([^\]]*)\]", dependencia)
        if encontrado:
            return [extra.strip() for extra in encontrado.group(1).split(",") if extra.strip()]
    return []


def servicios_sin_prohibir(extras: list[str], prohibidos: set[str]) -> list[str]:
    """Los extras cuyo `mypy_boto3_<servicio>` (guiones como guiones bajos) no está prohibido."""
    return [
        f"mypy_boto3_{extra.replace('-', '_')}"
        for extra in extras
        if f"mypy_boto3_{extra.replace('-', '_')}" not in prohibidos
    ]


def _pyproject() -> dict[str, Any]:
    with (BACKEND / "pyproject.toml").open("rb") as archivo:
        return tomllib.load(archivo)


def test_cada_servicio_de_boto3_stubs_tiene_su_linea_en_banned_api() -> None:
    """FF-01b (ADR 0001): un servicio nuevo sin su línea en `banned-api` abre una puerta lateral."""
    pyproject = _pyproject()
    extras = extras_de_boto3_stubs(pyproject["dependency-groups"]["dev"])
    prohibidos = set(pyproject["tool"]["ruff"]["lint"]["flake8-tidy-imports"]["banned-api"])

    assert extras, "no se han encontrado los extras de boto3-stubs en pyproject.toml"
    assert servicios_sin_prohibir(extras, prohibidos) == []


def test_el_comprobador_de_banned_api_detecta_un_servicio_sin_linea() -> None:
    prohibidos = {"mypy_boto3_dynamodb", "mypy_boto3_bedrock_runtime"}

    assert servicios_sin_prohibir(["dynamodb", "scheduler"], prohibidos) == ["mypy_boto3_scheduler"]


def test_el_comprobador_de_banned_api_convierte_los_guiones() -> None:
    assert servicios_sin_prohibir(["bedrock-runtime"], {"mypy_boto3_bedrock_runtime"}) == []
    assert servicios_sin_prohibir(["bedrock-runtime"], {"mypy_boto3_bedrock-runtime"}) == [
        "mypy_boto3_bedrock_runtime"
    ]


def test_el_comprobador_de_extras_lee_la_linea_de_boto3_stubs() -> None:
    dependencias = ["ruff==0.17.6", "boto3-stubs[events, s3,cognito-idp]==1.42.97"]

    assert extras_de_boto3_stubs(dependencias) == ["events", "s3", "cognito-idp"]
    assert extras_de_boto3_stubs(["ruff==0.17.6"]) == []


# --- FF-02 ---------------------------------------------------------------------------------

# Capa -> capas de la MISMA pieza que no puede importar.
PROHIBIDAS: dict[str, tuple[str, ...]] = {
    "dominio": ("aplicacion", "infraestructura", "entrada"),
    "aplicacion": ("infraestructura", "entrada"),
    "infraestructura": ("entrada",),
}


def imports_hacia_arriba(codigo: str, pieza: str, capa: str) -> list[str]:
    """Los módulos de `pieza` (`contextos.x`, `plataforma.y`) en capas que `capa` no puede usar."""
    prohibidas = {f"{pieza}.{otra}" for otra in PROHIBIDAS.get(capa, ())}
    return sorted(
        {
            modulo
            for modulo in modulos_importados(codigo)
            if any(modulo == p or modulo.startswith(p + ".") for p in prohibidas)
        }
    )


def test_las_dependencias_van_siempre_hacia_dentro() -> None:
    """FF-02 (CLAUDE.md 3.2): entrada -> aplicacion -> dominio; infraestructura -> aplicacion y
    dominio. Nunca al revés, dentro de cada contexto y de cada pieza de `plataforma/`."""
    piezas = piezas_hexagonales()
    assert len(piezas) >= 11  # 7 contextos y 4 piezas de plataforma
    infracciones = []
    for pieza, carpeta in piezas:
        for archivo in archivos_python(carpeta):
            capa = capa_de(archivo, carpeta)
            if capa is None:
                continue
            for modulo in imports_hacia_arriba(archivo.read_text(encoding="utf-8"), pieza, capa):
                infracciones.append(f"{relativo(archivo)} ({capa}) importa {modulo}")

    assert infracciones == []


def test_el_comprobador_de_capas_detecta_los_imports_hacia_arriba() -> None:
    codigo = (
        "from contextos.x.infraestructura.repo import R\n"
        "import contextos.x.entrada.api\n"
        "from contextos.x import infraestructura\n"
    )

    assert imports_hacia_arriba(codigo, "contextos.x", "aplicacion") == [
        "contextos.x.entrada.api",
        "contextos.x.infraestructura",
        "contextos.x.infraestructura.repo",
        "contextos.x.infraestructura.repo.R",
    ]


def test_el_comprobador_de_capas_detecta_el_import_dentro_de_dominio_y_de_una_funcion() -> None:
    codigo = "def f() -> None:\n    import plataforma.y.aplicacion.caso\n"

    assert imports_hacia_arriba(codigo, "plataforma.y", "dominio") == [
        "plataforma.y.aplicacion.caso"
    ]


def test_el_comprobador_de_capas_admite_lo_que_va_hacia_dentro() -> None:
    codigo = (
        "from contextos.x.dominio.cosa import Cosa\n"
        "from contextos.x.aplicacion.repo import Repo\n"
        "from contextos.x.infraestructura.item import a_item\n"
        "from compartido.mes import Mes\n"
    )

    assert imports_hacia_arriba(codigo, "contextos.x", "aplicacion") == [
        "contextos.x.infraestructura.item",
        "contextos.x.infraestructura.item.a_item",
    ]
    # entrada puede importar infraestructura, y infraestructura puede importar aplicacion
    assert imports_hacia_arriba(codigo, "contextos.x", "entrada") == []
    assert imports_hacia_arriba(codigo, "contextos.x", "infraestructura") == []


def test_un_prefijo_parecido_no_cuenta() -> None:
    codigo = "from contextos.x.infraestructuras import algo\nimport contextos.xx.entrada\n"

    assert imports_hacia_arriba(codigo, "contextos.x", "dominio") == []
