"""Fitness function de secretos (ADR 0035): FF-24.

CLAUDE.md 4, "Seguridad": nunca escribir secretos reales en `docs/`, el registro, los ADRs ni los
tests. Hasta ahora solo lo vigilaban los hooks de los subagentes (auditoría H-03); aquí lo
comprueba el CI en todo `docs/`, `infra/`, `scripts/` y `backend/tests/`.

Los patrones se leen del propio hook (`.claude/hooks/agentes/sin-secretos.sh`): una sola fuente.
En `backend/tests/` se aplica el juego reducido, como hace el hook (sin las contraseñas en JSON
o YAML, que en los tests son ficticias a propósito).

Los ejemplos malos de este archivo se construyen en tiempo de ejecución, concatenando trozos: si
estuvieran escritos de una vez, esta fitness function se detectaría a sí misma.
"""

import re
import shlex
import subprocess
from pathlib import Path

import pytest

from tests.arquitectura.analisis import RAIZ, problemas_de_excepciones

HOOK = RAIZ / ".claude" / "hooks" / "agentes" / "sin-secretos.sh"

# Ruta (desde la raíz del repositorio) -> motivo.
EXCEPCIONES = {
    "scripts/probar-hooks-agentes.sh": (
        "ejemplos ficticios de las pruebas del harness: son la prueba de sin-secretos.sh (ADR 0031)"
    ),
}

# Falsos positivos acotados a una línea concreta (no al archivo entero): el resto del archivo se
# sigue revisando. `password: contrasena` es el argumento de signUp de Amplify, una variable y no
# un secreto (ADR 0035); amplify.ts es el archivo de autenticación y no debe quedar sin revisar.
LINEAS_PERMITIDAS: dict[str, str] = {
    "frontend/src/autenticacion/amplify.ts": "password: contrasena",
}


def _a_python(patron_ere: str) -> re.Pattern[str]:
    """Pasa una expresión de `grep -E` a Python (solo cambia la clase POSIX de espacios)."""
    return re.compile(patron_ere.replace("[:space:]", r"\s"))


def _patrones_de_un_bloque(bloque: str) -> list[re.Pattern[str]]:
    palabras = shlex.split(bloque)
    return [_a_python(palabras[i + 1]) for i, p in enumerate(palabras[:-1]) if p == "-e"]


def leer_patrones(script: str) -> tuple[list[re.Pattern[str]], list[re.Pattern[str]]]:
    """(patrones base, patrones extra fuera de los tests) del script `sin-secretos.sh`."""
    base = re.search(r"^patrones=\(\n(.*?)\n\)", script, re.MULTILINE | re.DOTALL)
    extra = re.search(r"patrones\+=\(\s*\n(.*?)\n\s*\) ;;", script, re.DOTALL)
    if base is None or extra is None:
        raise AssertionError(
            "No se han encontrado los bloques `patrones=(...)` y `patrones+=(...)` en "
            ".claude/hooks/agentes/sin-secretos.sh: ha cambiado su formato, actualiza este test."
        )
    return _patrones_de_un_bloque(base.group(1)), _patrones_de_un_bloque(extra.group(1))


def lineas_con_secretos(texto: str, patrones: list[re.Pattern[str]]) -> list[int]:
    return [
        numero
        for numero, linea in enumerate(texto.splitlines(), start=1)
        if any(patron.search(linea) for patron in patrones)
    ]


# Del usuario, no del proyecto: nunca se revisan. Y carpetas generadas o de dependencias.
SIEMPRE_EXCLUIDOS = (".agents/", "skills-lock.json")
CARPETAS_IGNORADAS = {".venv", "__pycache__", "node_modules", "dist", ".git"}
# Carpetas de la raíz que se revisan (además de los archivos sueltos de la raíz).
CARPETAS_REVISADAS = ("docs/", "infra/", "scripts/", "backend/tests/", ".github/", "frontend/")


def es_de_pruebas(relativo: str) -> bool:
    """Los tests llevan contraseñas ficticias a propósito: el juego reducido, como en el hook."""
    return relativo.startswith(("backend/tests/", "frontend/src/pruebas/")) or relativo.endswith(
        (".test.ts", ".test.tsx")
    )


def es_revisable(relativo: str) -> bool:
    """Si una ruta (desde la raíz, con `/`) entra en la comprobación."""
    partes = relativo.split("/")
    if relativo.startswith(SIEMPRE_EXCLUIDOS) or CARPETAS_IGNORADAS & set(partes):
        return False
    return len(partes) == 1 or relativo.startswith(CARPETAS_REVISADAS)


def _rutas_que_git_conoce() -> list[str] | None:
    """Archivos versionados o nuevos y no ignorados; None si no hay git (o falla)."""
    try:
        salida = subprocess.run(
            ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=RAIZ,
            capture_output=True,
            check=True,
            timeout=30,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return [ruta.decode("utf-8") for ruta in salida.split(b"\0") if ruta]


def _rutas_recorriendo_el_disco() -> list[str]:
    """Respaldo sin git: todo salvo lo de `CARPETAS_IGNORADAS`."""
    return [
        ruta.relative_to(RAIZ).as_posix()
        for ruta in sorted(RAIZ.rglob("*"))
        if ruta.is_file() and not CARPETAS_IGNORADAS & set(ruta.relative_to(RAIZ).parts)
    ]


def archivos_a_revisar() -> list[Path]:
    """Los archivos de `docs/`, `infra/`, `scripts/`, `backend/tests/`, `.github/`, `frontend/` y
    la raíz que Git conoce y no ignora (un `.env` o `.tfvars` local ignorado no cuenta)."""
    rutas = _rutas_que_git_conoce()
    if rutas is None:
        rutas = _rutas_recorriendo_el_disco()
    return [RAIZ / r for r in sorted(set(rutas)) if es_revisable(r) and (RAIZ / r).is_file()]


def _leer(ruta: Path) -> str | None:
    try:
        return ruta.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return None  # un binario (imagen, zip): no es texto


def test_no_hay_secretos_en_el_repositorio() -> None:
    """FF-24 (CLAUDE.md 4): sin claves, JWT, claves privadas ni contraseñas en la CLI."""
    base, extra = leer_patrones(HOOK.read_text(encoding="utf-8"))
    assert base and extra
    problemas = []
    revisados = 0
    for ruta in archivos_a_revisar():
        relativo = ruta.relative_to(RAIZ).as_posix()
        if relativo in EXCEPCIONES:
            continue
        texto = _leer(ruta)
        if texto is None:
            continue
        revisados += 1
        patrones = base if es_de_pruebas(relativo) else base + extra
        lineas = texto.splitlines()
        permitida = LINEAS_PERMITIDAS.get(relativo)
        problemas += [
            f"{relativo}:{n}"
            for n in lineas_con_secretos(texto, patrones)
            if permitida is None or lineas[n - 1].strip().rstrip(",") != permitida
        ]

    assert revisados > 150
    assert not problemas, "Posibles secretos (usa un marcador):\n" + "\n".join(problemas)


def test_se_revisan_las_carpetas_nuevas_y_se_excluye_lo_del_usuario() -> None:
    revisados = {r.relative_to(RAIZ).as_posix() for r in archivos_a_revisar()}

    assert {"README.md", "Makefile", ".github/workflows/ci.yml"} <= revisados
    assert any(r.startswith("frontend/src/") for r in revisados)
    assert not any(r.startswith((".agents/", "frontend/node_modules/")) for r in revisados)
    assert "skills-lock.json" not in revisados


def test_es_revisable_filtra_por_carpeta_y_excluye_lo_del_usuario() -> None:
    assert es_revisable("README.md")
    assert es_revisable("CHANGELOG.md")
    assert es_revisable(".github/workflows/ci.yml")
    assert es_revisable("frontend/src/App.tsx")
    assert es_revisable("docs/estado.md")
    assert not es_revisable("frontend/node_modules/x/index.js")
    assert not es_revisable("frontend/dist/index.html")
    assert not es_revisable(".agents/skills/x/SKILL.md")
    assert not es_revisable("skills-lock.json")
    assert not es_revisable("backend/contextos/x.py")  # fuera de las carpetas revisadas


def test_las_pruebas_usan_el_juego_reducido() -> None:
    assert es_de_pruebas("backend/tests/unit/test_x.py")
    assert es_de_pruebas("frontend/src/pruebas/api.ts")
    assert es_de_pruebas("frontend/src/App.test.tsx")
    assert not es_de_pruebas("scripts/invitar-persona.sh")
    assert not es_de_pruebas("frontend/src/App.tsx")


def test_un_archivo_ignorado_por_git_no_se_revisa() -> None:
    """`.env` y `*.tfvars` están en .gitignore: un secreto local no da rojo, y no se sube."""
    if _rutas_que_git_conoce() is None:
        pytest.skip("sin git")
    conocidas = set(_rutas_que_git_conoce() or [])

    assert ".env" not in conocidas
    assert "infra/terraform.tfvars" not in conocidas


def test_las_excepciones_de_secretos_citan_su_fuente_y_existen() -> None:
    assert problemas_de_excepciones(EXCEPCIONES) == []


def test_cada_linea_permitida_sigue_existiendo_y_solo_cubre_esa_linea() -> None:
    """Una línea permitida que ya no está es una excepción huérfana; y otra línea con un secreto
    en el mismo archivo debe seguir detectándose."""
    base, extra = leer_patrones(HOOK.read_text(encoding="utf-8"))
    for relativo, permitida in LINEAS_PERMITIDAS.items():
        lineas = (RAIZ / relativo).read_text(encoding="utf-8").splitlines()
        assert any(linea.strip().rstrip(",") == permitida for linea in lineas), relativo
        # La misma clave con otro valor (el patrón del hook mira valores sin comillas) se detecta
        # y no coincide con la línea permitida.
        malo = "  password" + ": " + "Hunter" + "2" + "Secreto,"
        assert lineas_con_secretos(malo, base + extra) == [1], relativo
        assert malo.strip().rstrip(",") != permitida


# --- El comprobador ------------------------------------------------------------------------


def _patrones() -> tuple[list[re.Pattern[str]], list[re.Pattern[str]]]:
    return leer_patrones(HOOK.read_text(encoding="utf-8"))


def _ejemplos_malos() -> dict[str, str]:
    """Construidos en tiempo de ejecución: ninguno aparece escrito de una vez en este archivo."""
    clave_aws = "AKI" + "A" + "ABCDEFGHIJKLMNOP"
    cabecera = "ey" + "J" + "hbGciOiJIUzI1NiJ9"
    cuerpo = "ey" + "J" + "zdWIiOiIxMjM0NTY3ODkwIn0"
    jwt = f"{cabecera}.{cuerpo}." + "A" * 100
    return {
        "clave de acceso de AWS": f"clave = {clave_aws}",
        "clave temporal de AWS": "x = AS" + "IA" + "ABCDEFGHIJKLMNOP",
        "clave privada": "-----BEGIN " + "RSA PRIVATE" + " KEY-----",
        "secret key": "aws_secret" + "_access_key = x",
        "JWT con firma": f"token {jwt}",
        "contraseña en la CLI": "aws admin-create-user --temporary-" + "password hunter2",
        "contraseña corta en la CLI": "cmd --pass" + "word=hunter2",
    }


@pytest.mark.parametrize("caso", sorted(_ejemplos_malos()))
def test_el_comprobador_detecta_cada_forma_de_secreto(caso: str, tmp_path: Path) -> None:
    archivo = tmp_path / "ejemplo.txt"
    archivo.write_text(_ejemplos_malos()[caso] + "\n", encoding="utf-8")
    base, _ = _patrones()

    assert lineas_con_secretos(archivo.read_text(encoding="utf-8"), base) == [1], caso


def test_el_comprobador_detecta_la_contrasena_en_json_y_yaml_fuera_de_los_tests() -> None:
    base, extra = _patrones()
    en_json = '{"Temporary' + 'Password": "abc"}'
    en_yaml = "pass" + "word: abc"

    assert lineas_con_secretos(en_json, base) == []  # el juego reducido, como en los tests
    assert lineas_con_secretos(en_json, base + extra) == [1]
    assert lineas_con_secretos(en_yaml, base + extra) == [1]


def test_el_comprobador_admite_los_marcadores() -> None:
    base, extra = _patrones()
    marcadores = (
        "aws cognito-idp admin-create-user --temporary-password <CONTRASEÑA_TEMPORAL>\n"
        'aws x --password "$CONTRASENA"\n'
        "cuenta: <CUENTA>\n"
        'password: "$CONTRASENA"\n'
        "token: <TOKEN>\n"
    )

    assert lineas_con_secretos(marcadores, base + extra) == []


def test_el_comprobador_ignora_un_jwt_corto_de_prueba() -> None:
    base, _ = _patrones()
    corto = "ey" + "J" + "abcdefghij" + "." + "ey" + "J" + "abcdefghij" + ".firma-ficticia"

    assert lineas_con_secretos(corto, base) == []


def test_si_cambia_el_formato_del_hook_el_test_falla_con_un_mensaje_claro() -> None:
    with pytest.raises(AssertionError, match="sin-secretos.sh"):
        leer_patrones("#!/bin/bash\nexit 0\n")
