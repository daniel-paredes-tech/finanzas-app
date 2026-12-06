"""Reglas de acoplamiento que ruff no puede comprobar (ADR 0001, CLAUDE.md 3.2).

Los contextos no se importan entre sí: solo se comunican con eventos de dominio. El hook
calidad-tras-editar.sh lo vigila, pero solo en lo que edita Claude; este test lo comprueba en
todo el código en cada `make test`.
"""

import ast
from pathlib import Path

CONTEXTOS = Path(__file__).resolve().parents[2] / "contextos"


def imports_de_otros_contextos(codigo: str, contexto: str) -> list[str]:
    """Los módulos `contextos.<otro>...` que importa `codigo`, si es del contexto `contexto`."""
    modulos: list[str] = []
    for nodo in ast.walk(ast.parse(codigo)):
        if isinstance(nodo, ast.Import):
            modulos += [alias.name for alias in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            modulos.append(nodo.module)
            # "from contextos import plantillas" también es importar otro contexto.
            if nodo.module == "contextos":
                modulos += [f"contextos.{alias.name}" for alias in nodo.names]
    return [m for m in modulos if m.startswith("contextos.") and m.split(".")[1] != contexto]


def test_ningun_contexto_importa_otro() -> None:
    infracciones = [
        f"{archivo.relative_to(CONTEXTOS)} importa {modulo}"
        for archivo in sorted(CONTEXTOS.glob("*/**/*.py"))
        for modulo in imports_de_otros_contextos(
            archivo.read_text(encoding="utf-8"), archivo.relative_to(CONTEXTOS).parts[0]
        )
    ]

    assert infracciones == []


def test_el_comprobador_detecta_las_tres_formas_de_importar() -> None:
    # Prueba que el comprobador detecta las tres formas: si no, el test anterior podría pasar
    # sin demostrar nada.
    codigo = (
        "import contextos.plantillas.dominio\n"
        "from contextos.plantillas.dominio.plantilla import Plantilla\n"
        "from contextos import plantillas\n"
        "from contextos.transacciones.dominio.tipo import Tipo\n"  # el propio: permitido
        "from compartido.mes import Mes\n"
    )

    assert imports_de_otros_contextos(codigo, "transacciones") == [
        "contextos.plantillas.dominio",
        "contextos.plantillas.dominio.plantilla",
        "contextos.plantillas",
    ]
