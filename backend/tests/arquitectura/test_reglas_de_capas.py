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


# --- La única puerta de un contexto: publicacion/ (ADR 0015) -----------------------------

BACKEND = CONTEXTOS.parent
PUEDEN_IMPORTAR_PUBLICACION = ("plataforma", "migraciones", "tests")


def modulos_importados(codigo: str) -> list[str]:
    """Todos los módulos que importa `codigo`, con `from a import b` también como `a.b` (b puede
    ser un submódulo, y así no se escapa `from contextos.transacciones import publicacion`)."""
    modulos: list[str] = []
    for nodo in ast.walk(ast.parse(codigo)):
        if isinstance(nodo, ast.Import):
            modulos += [alias.name for alias in nodo.names]
        elif isinstance(nodo, ast.ImportFrom) and nodo.module:
            modulos.append(nodo.module)
            modulos += [f"{nodo.module}.{alias.name}" for alias in nodo.names]
    return modulos


def es_publicacion(modulo: str) -> bool:
    partes = modulo.split(".")
    return len(partes) >= 3 and partes[0] == "contextos" and partes[2] == "publicacion"


def _archivos(carpeta: Path) -> list[Path]:
    return [r for r in sorted(carpeta.rglob("*.py")) if ".venv" not in r.parts]


def test_solo_plataforma_y_migraciones_importan_la_publicacion_de_un_contexto() -> None:
    infracciones = []
    for archivo in _archivos(BACKEND):
        relativo = archivo.relative_to(BACKEND)
        if relativo.parts[0] in PUEDEN_IMPORTAR_PUBLICACION:
            continue
        # El propio paquete publicacion/ se importa a sí mismo.
        if relativo.parts[:1] == ("contextos",) and relativo.parts[2:3] == ("publicacion",):
            continue
        infracciones += [
            f"{relativo} importa {modulo}"
            for modulo in modulos_importados(archivo.read_text(encoding="utf-8"))
            if es_publicacion(modulo)
        ]

    assert infracciones == []


def test_plataforma_solo_importa_la_publicacion_de_los_contextos() -> None:
    """Ni su dominio, ni sus casos de uso, ni sus repositorios: solo la puerta pública."""
    infracciones = [
        f"{archivo.relative_to(BACKEND)} importa {modulo}"
        for archivo in _archivos(BACKEND / "plataforma")
        for modulo in modulos_importados(archivo.read_text(encoding="utf-8"))
        if modulo.startswith("contextos.")
        and len(modulo.split(".")) >= 3
        and not es_publicacion(modulo)
    ]

    assert infracciones == []


def test_el_comprobador_de_publicacion_detecta_todas_las_formas() -> None:
    codigo = (
        "import contextos.transacciones.publicacion.traductor\n"
        "from contextos.transacciones.publicacion.traductor import traducir\n"
        "from contextos.transacciones import publicacion\n"
        "from contextos.transacciones.dominio import tipo\n"
    )

    assert [m for m in modulos_importados(codigo) if es_publicacion(m)] == [
        "contextos.transacciones.publicacion.traductor",
        "contextos.transacciones.publicacion.traductor",
        "contextos.transacciones.publicacion.traductor.traducir",
        "contextos.transacciones.publicacion",
    ]


def test_los_traductores_publicos_no_cargan_aws() -> None:
    """ADR 0015: el traductor es puro. Importa formatos de su `infraestructura/`, donde ruff sí
    permite AWS: un import de boto3 allí entraría en el publicador sin que el lint avisara
    (revisión de arquitectura de la etapa 5, R3). Se comprueba en un proceso limpio."""
    import subprocess
    import sys

    # Todos los traductores de `contextos/*/publicacion/`, descubiertos con glob (auditoría H-05:
    # la lista fija dejaba fuera `recurrentes` e `importacion`).
    traductores = sorted(CONTEXTOS.glob("*/publicacion/traductor.py"))
    assert len(traductores) >= 4
    importaciones = "".join(
        f"import contextos.{traductor.parts[-3]}.publicacion.traductor\n"
        for traductor in traductores
    )
    codigo = (
        "import sys\n"
        f"{importaciones}"
        "cargados = [m for m in sys.modules if m.split('.')[0] in "
        "('boto3', 'botocore', 'aws_lambda_powertools')]\n"
        "print(','.join(sorted(cargados)))\n"
    )
    resultado = subprocess.run(
        [sys.executable, "-c", codigo], cwd=BACKEND, capture_output=True, text=True, check=True
    )

    assert resultado.stdout.strip() == ""


# --- Lo que un contexto puede usar de plataforma/: cupo (ADR 0019) y trazas (ADR 0042) -----

DE_PLATAFORMA_PARA_LOS_CONTEXTOS = ("plataforma.cupo.entrada", "plataforma.trazas.entrada")


def _importa_plataforma(modulo: str) -> bool:
    return modulo == "plataforma" or modulo.startswith("plataforma.")


def test_los_contextos_solo_importan_cupo_y_trazas_de_plataforma_y_solo_desde_entrada() -> None:
    """La entrada de cada API instala el cupo (`plataforma.cupo.entrada`) y la de cada Lambda crea
    su trazador (`plataforma.trazas.entrada`). Ni el dominio, ni los
    casos de uso, ni los adaptadores, ni la publicación de un contexto dependen de plataforma/,
    y ningún contexto usa el publicador."""
    infracciones = []
    for archivo in _archivos(CONTEXTOS):
        relativo = archivo.relative_to(CONTEXTOS)
        es_entrada = relativo.parts[1:2] == ("entrada",)
        for modulo in modulos_importados(archivo.read_text(encoding="utf-8")):
            if not _importa_plataforma(modulo):
                continue
            permitido = es_entrada and modulo.startswith(DE_PLATAFORMA_PARA_LOS_CONTEXTOS)
            if not permitido:
                infracciones.append(f"{relativo} importa {modulo}")

    assert infracciones == []


def test_compartido_no_depende_de_contextos_ni_de_plataforma() -> None:
    """compartido/ es la base: lo usan todos y no usa a nadie (CLAUDE.md, sección 5)."""
    infracciones = [
        f"{archivo.relative_to(BACKEND)} importa {modulo}"
        for archivo in _archivos(BACKEND / "compartido")
        for modulo in modulos_importados(archivo.read_text(encoding="utf-8"))
        if _importa_plataforma(modulo) or modulo == "contextos" or modulo.startswith("contextos.")
    ]

    assert infracciones == []


def test_toda_api_responde_sin_cache() -> None:
    """Mantenimiento 01: cada handler de API envuelve su respuesta con `sin_cache` (también los
    errores, las respuestas repetidas por idempotencia y el 429 del cupo, que salen de
    `resolve`). Una API nueva que lo olvide hace fallar este test."""
    apis = sorted(CONTEXTOS.glob("*/entrada/api.py"))
    assert len(apis) >= 7
    sin_envolver = [
        str(api.relative_to(CONTEXTOS))
        for api in apis
        if "return sin_cache(_app().resolve(event, context))" not in api.read_text(encoding="utf-8")
    ]
    assert sin_envolver == []
