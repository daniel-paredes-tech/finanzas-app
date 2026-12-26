"""Ayudas de las fitness functions (ADR 0035): recorrer el código, leer imports con `ast` y leer
JSON y YAML. Sin AWS, sin moto y sin red.

Las rutas salen de `Path(__file__)`, nunca del directorio de trabajo.
"""

import ast
import json
import re
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

import yaml

RAIZ = Path(__file__).resolve().parents[3]
BACKEND = RAIZ / "backend"
CONTEXTOS = BACKEND / "contextos"
PLATAFORMA = BACKEND / "plataforma"
COMPARTIDO = BACKEND / "compartido"
MIGRACIONES = BACKEND / "migraciones"
CONTRATOS = RAIZ / "contratos"
INFRA = RAIZ / "infra"
PLANTILLAS_LAMBDA = INFRA / "terraform" / "politicas" / "lambda"
DOCS = RAIZ / "docs"

CAPAS = ("dominio", "aplicacion", "infraestructura", "entrada", "publicacion")


# Valores de ejemplo de `local.variables_politicas` (infra/terraform/lambdas.tf).
VARIABLES_DE_PLANTILLA = {
    "cuenta": "123456789012",
    "region": "eu-south-2",
    "id_user_pool": "eu-south-2_prueba",
    "bucket_portabilidad": "finanzas-portabilidad-abc123",
    "bucket_tickets": "finanzas-tickets-abc123",
    "bucket_importaciones": "finanzas-importaciones-abc123",
}


def politicas_de_lambda() -> dict[str, dict[str, Any]]:
    """Rol -> política de cada Lambda, desde las plantillas que aplica Terraform (ADR 0040).

    Una variable desconocida es un `KeyError`: hay que añadirla a `VARIABLES_DE_PLANTILLA`.
    """
    return {
        f"finanzas-{ruta.name.removesuffix('.json.tftpl')}": json.loads(
            re.sub(
                r"\$\{(\w+)\}",
                lambda m: VARIABLES_DE_PLANTILLA[m[1]],
                ruta.read_text(encoding="utf-8"),
            )
        )
        for ruta in sorted(PLANTILLAS_LAMBDA.glob("*.json.tftpl"))
    }


def archivos_python(carpeta: Path) -> list[Path]:
    """Los `.py` de `carpeta`, sin `.venv`, sin cachés y sin `tests/`."""
    return [
        ruta
        for ruta in sorted(carpeta.rglob("*.py"))
        if not {".venv", "__pycache__", "tests"} & set(ruta.relative_to(carpeta).parts)
    ]


def codigo_de_produccion() -> list[Path]:
    """Todo el código desplegable: `compartido/`, `contextos/`, `plataforma/` y `migraciones/`."""
    return [
        ruta
        for carpeta in (COMPARTIDO, CONTEXTOS, PLATAFORMA, MIGRACIONES)
        for ruta in archivos_python(carpeta)
    ]


def relativo(ruta: Path) -> str:
    """La ruta respecto a `backend/` (o a la raíz si no está dentro), con `/`."""
    try:
        return ruta.relative_to(BACKEND).as_posix()
    except ValueError:
        return ruta.relative_to(RAIZ).as_posix()


def modulos_importados(codigo: str) -> list[str]:
    """Todos los módulos que importa `codigo`, también los de `if TYPE_CHECKING:` y los de dentro
    de funciones. `from a import b` cuenta como `a` y como `a.b` (b puede ser un submódulo)."""
    modulos: list[str] = []
    for nodo in ast.walk(ast.parse(codigo)):
        if isinstance(nodo, ast.Import):
            modulos += [alias.name for alias in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            modulos.append(nodo.module)
            modulos += [f"{nodo.module}.{alias.name}" for alias in nodo.names]
    return modulos


def piezas_hexagonales() -> list[tuple[str, Path]]:
    """Cada contexto y cada pieza de `plataforma/`: (`contextos.x`, carpeta)."""
    piezas = [(f"contextos.{c.name}", c) for c in sorted(CONTEXTOS.iterdir()) if _es_pieza(c)]
    piezas += [(f"plataforma.{p.name}", p) for p in sorted(PLATAFORMA.iterdir()) if _es_pieza(p)]
    return piezas


def _es_pieza(carpeta: Path) -> bool:
    return carpeta.is_dir() and carpeta.name != "__pycache__" and (carpeta / "__init__.py").exists()


def capa_de(archivo: Path, pieza: Path) -> str | None:
    """La capa (`dominio`, `entrada`...) de un archivo dentro de su pieza, o None si va suelto."""
    partes = archivo.relative_to(pieza).parts
    return partes[0] if len(partes) > 1 and partes[0] in CAPAS else None


def api_de_los_contextos() -> list[Path]:
    return sorted(CONTEXTOS.glob("*/entrada/api.py"))


def leer_json(ruta: Path) -> Any:
    return json.loads(ruta.read_text(encoding="utf-8"))


def leer_yaml(ruta: Path) -> Any:
    return yaml.safe_load(ruta.read_text(encoding="utf-8"))


def verbos_de_decoradores_app(codigo: str) -> list[tuple[str, str, ast.FunctionDef]]:
    """`@app.<verbo>("<ruta>")` de un módulo: (verbo, ruta con `{x}`, función decorada)."""
    encontrados: list[tuple[str, str, ast.FunctionDef]] = []
    for nodo in ast.walk(ast.parse(codigo)):
        if not isinstance(nodo, ast.FunctionDef):
            continue
        for decorador in nodo.decorator_list:
            if (
                isinstance(decorador, ast.Call)
                and isinstance(decorador.func, ast.Attribute)
                and isinstance(decorador.func.value, ast.Name)
                and decorador.func.value.id == "app"
                and decorador.func.attr in {"get", "post", "put", "delete", "patch"}
                and decorador.args
                and isinstance(decorador.args[0], ast.Constant)
                and isinstance(decorador.args[0].value, str)
            ):
                ruta = re.sub(r"<([A-Za-z_]+?)_?>", r"{\1}", decorador.args[0].value)
                encontrados.append((decorador.func.attr, ruta, nodo))
    return encontrados


def llamadas_a(nodo: ast.AST) -> set[str]:
    """Los nombres de las funciones llamadas dentro de `nodo` (`f(...)` y `x.f(...)` como `f`)."""
    nombres: set[str] = set()
    for hijo in ast.walk(nodo):
        if isinstance(hijo, ast.Call):
            if isinstance(hijo.func, ast.Name):
                nombres.add(hijo.func.id)
            elif isinstance(hijo.func, ast.Attribute):
                nombres.add(hijo.func.attr)
    return nombres


def problemas_de_excepciones(excepciones: Mapping[str, str], existe: Any = None) -> list[str]:
    """Cada excepción de una fitness function debe citar un ADR o una línea de "Pendiente", y su
    ruta debe seguir existiendo (relativa a `backend/` o a la raíz del repositorio)."""
    problemas: list[str] = []
    for ruta, motivo in excepciones.items():
        if "ADR 0" not in motivo and "Pendiente" not in motivo:
            problemas.append(f"{ruta}: el motivo no cita un ADR ni 'Pendiente': {motivo!r}")
        if existe is None:
            existe_ruta = (BACKEND / ruta).exists() or (RAIZ / ruta).exists()
        else:
            existe_ruta = bool(existe(ruta))
        if not existe_ruta:
            problemas.append(f"{ruta}: la excepción apunta a un archivo que ya no existe")
    return problemas


def lineas_de(ruta: Path) -> int:
    return len(ruta.read_text(encoding="utf-8").splitlines())


def recorrer(carpeta: Path, patron: str) -> Iterator[Path]:
    yield from sorted(carpeta.glob(patron))
