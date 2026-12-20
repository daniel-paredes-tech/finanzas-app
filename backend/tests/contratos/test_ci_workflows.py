"""Los cuatro workflows de GitHub Actions cumplen las reglas del plan (mejora 02, ADR 0032).

Cada regla es una función pura (nombre, texto, documento) -> lista de errores. Los tests la aplican
a los archivos reales de .github/workflows/ y, para cada caso límite, a un documento mutado en
memoria. Ojo: PyYAML lee la clave `on:` como el booleano True.
"""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

RAIZ = Path(__file__).resolve().parents[3]
CARPETA = RAIZ / ".github" / "workflows"

CI = "ci.yml"
STAGING = "cd-staging.yml"
PRODUCCION = "cd-produccion.yml"
BLOQUEO = "bloqueo-linux.yml"
NOMBRES = (CI, STAGING, PRODUCCION, BLOQUEO)

# Tabla 3.4 del plan: acción -> (SHA del commit, etiqueta del comentario). Al actualizar una
# acción cambian a la vez este diccionario y el workflow, y el revisor lo ve en el diff.
ACCIONES: dict[str, tuple[str, str]] = {
    "actions/checkout": ("3d3c42e5aac5ba805825da76410c181273ba90b1", "v7.0.1"),
    "actions/setup-python": ("6d4fd22b20465ccc0f7354476588e8df7c9ca0e0", "v7.1.0"),
    "actions/setup-node": ("8fccf151e3ba8038c300f83b40c8fd1e94f9c5ce", "v7.2.0"),
    "actions/upload-artifact": ("cf430e030ddbb5b0abf93d22962f4752f3646cd9", "v7.0.2"),
    "actions/download-artifact": ("9000827ccba6bdab643e8b6fd33ac0654aef8333", "v8.0.2"),
    "aws-actions/configure-aws-credentials": (
        "dc15517bef6b1d2dbba9c6871a971c61ecfbc08e",
        "v6.3.2",
    ),
}

Documento = dict[Any, Any]  # las claves de PyYAML pueden ser booleanas (`on:` es True)
Regla = Callable[[str, str, Documento], list[str]]


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------
def cargar(texto: str, nombre: str) -> tuple[str, Documento]:
    documento = yaml.safe_load(texto)
    if not isinstance(documento, dict):
        pytest.fail(f"{nombre} no es un documento YAML con claves")
    return texto, documento


def leer(nombre: str) -> tuple[str, Documento]:
    ruta = CARPETA / nombre
    if not ruta.is_file():
        pytest.fail(f"Falta .github/workflows/{nombre}: el implementador debe crearlo")
    return cargar(ruta.read_text(encoding="utf-8"), nombre)


def disparadores(documento: Documento) -> dict[str, Any]:
    bruto = documento.get("on", documento.get(True))
    if isinstance(bruto, dict):
        return bruto
    if isinstance(bruto, str):
        return {bruto: None}
    if isinstance(bruto, list):
        return dict.fromkeys(bruto)
    return {}


def trabajos(documento: Documento) -> dict[str, Documento]:
    return documento.get("jobs") or {}


def pasos(trabajo: Documento) -> list[Documento]:
    return trabajo.get("steps") or []


def todos_los_pasos(documento: Documento) -> list[tuple[str, Documento]]:
    return [
        (clave, paso) for clave, trabajo in trabajos(documento).items() for paso in pasos(trabajo)
    ]


def usa(paso: Documento, accion: str) -> bool:
    return str(paso.get("uses", "")).startswith(accion + "@")


def ejecuta(fragmento: str) -> Callable[[Documento], bool]:
    return lambda paso: fragmento in str(paso.get("run", ""))


def buscar(lista: list[Documento], condicion: Callable[[Documento], bool]) -> int:
    return next((i for i, paso in enumerate(lista) if condicion(paso)), -1)


def necesita(trabajo: Documento) -> list[str]:
    bruto = trabajo.get("needs")
    if isinstance(bruto, str):
        return [bruto]
    return list(bruto or [])


def permisos_de(trabajo: Documento) -> dict[str, Any]:
    permisos = trabajo.get("permissions")
    return permisos if isinstance(permisos, dict) else {}


def comandos(documento: Documento) -> str:
    return "\n".join(str(paso.get("run", "")) for _, paso in todos_los_pasos(documento))


# ---------------------------------------------------------------------------
# Reglas generales (se aplican a los cuatro workflows)
# ---------------------------------------------------------------------------
def regla_sin_disparadores_peligrosos(nombre: str, texto: str, documento: Documento) -> list[str]:
    prohibidos = ("pull_request_target", "workflow_run")
    return [
        f"{nombre}: usa el disparador {prohibido}, prohibido por el ADR 0032"
        for prohibido in prohibidos
        if prohibido in disparadores(documento)
    ]


def regla_sin_environment(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    if "environment" in documento:
        errores.append(f"{nombre}: declara `environment` (el sub dejaría de ser por ref)")
    for clave, trabajo in trabajos(documento).items():
        if "environment" in trabajo:
            errores.append(f"{nombre}: el job {clave} declara `environment`")
    return errores


def regla_permisos(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    if documento.get("permissions") != {}:
        errores.append(f"{nombre}: `permissions` arriba debe ser exactamente {{}}")
    for clave, trabajo in trabajos(documento).items():
        permisos = trabajo.get("permissions")
        if isinstance(permisos, str):
            errores.append(f"{nombre}: el job {clave} usa `permissions: {permisos}`")
        elif isinstance(permisos, dict):
            for permiso, valor in permisos.items():
                if valor == "write" and permiso != "id-token":
                    errores.append(f"{nombre}: el job {clave} pide `{permiso}: write`")
    return errores


def regla_id_token(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    con_token = sorted(
        clave
        for clave, trabajo in trabajos(documento).items()
        if permisos_de(trabajo).get("id-token") == "write"
    )
    esperados = ["desplegar"] if nombre in (STAGING, PRODUCCION) else []
    if con_token != esperados:
        errores.append(f"{nombre}: `id-token: write` solo en {esperados}, está en {con_token}")
    if nombre in (STAGING, PRODUCCION):
        permisos = (trabajos(documento).get("desplegar") or {}).get("permissions")
        if permisos != {"contents": "read", "id-token": "write"}:
            errores.append(f"{nombre}: `desplegar` solo con contents: read e id-token: write")
    return errores


USES = re.compile(
    r"^[ \t]*(?:-[ \t]+)?uses:[ \t]*(\S+)[ \t]*(?:#[ \t]*(.*?))?[ \t]*$",
    re.MULTILINE,
)


def regla_acciones_fijadas(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    for referencia, etiqueta in USES.findall(texto):
        if referencia.startswith("./"):
            continue
        accion, _, version = referencia.partition("@")
        if accion not in ACCIONES:
            errores.append(f"{nombre}: la acción {accion} no está en la lista blanca")
            continue
        sha, esperada = ACCIONES[accion]
        if version != sha:
            errores.append(f"{nombre}: {accion} debe fijarse al SHA {sha} (tiene `{version}`)")
        if etiqueta != esperada:
            errores.append(f"{nombre}: {accion} debe llevar el comentario `# {esperada}`")
    return errores


def regla_checkout_sin_credenciales(nombre: str, texto: str, documento: Documento) -> list[str]:
    return [
        f"{nombre}: el checkout del job {clave} necesita `persist-credentials: false`"
        for clave, paso in todos_los_pasos(documento)
        if usa(paso, "actions/checkout")
        and (paso.get("with") or {}).get("persist-credentials") is not False
    ]


def regla_runner_y_tiempo(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    for clave, trabajo in trabajos(documento).items():
        if "uses" in trabajo:
            continue  # llamada a otro workflow: no tiene runner propio
        if trabajo.get("runs-on") != "ubuntu-24.04":
            errores.append(f"{nombre}: el job {clave} debe llevar `runs-on: ubuntu-24.04`")
        minutos = trabajo.get("timeout-minutes")
        limite = 10 if clave == "desplegar" or nombre == BLOQUEO else 20
        if not isinstance(minutos, int) or isinstance(minutos, bool) or minutos > limite:
            errores.append(f"{nombre}: el job {clave} necesita `timeout-minutes` <= {limite}")
    return errores


def regla_sin_expresiones_en_run(nombre: str, texto: str, documento: Documento) -> list[str]:
    """Ningún `${{ }}` dentro de un `run:`: lo que necesite el script llega por `env:`."""
    return [
        f"{nombre}: un `run:` del job {clave} lleva `${{{{` (pasa el valor por env:)"
        for clave, paso in todos_los_pasos(documento)
        if isinstance(paso.get("run"), str) and "${{" in paso["run"]
    ]


def regla_download_artifact_minimo(nombre: str, texto: str, documento: Documento) -> list[str]:
    """`download-artifact` solo con `name` y `path` (ni `run-id`, ni token, ni repositorio)."""
    errores = []
    for clave, paso in todos_los_pasos(documento):
        if not usa(paso, "actions/download-artifact"):
            continue
        con = paso.get("with") or {}
        de_mas = sorted(set(con) - {"name", "path"})
        if de_mas:
            errores.append(f"{nombre}: download-artifact del job {clave} lleva {de_mas}")
        if "name" not in con:
            errores.append(f"{nombre}: download-artifact del job {clave} necesita `name`")
    return errores


def regla_sin_secretos(nombre: str, texto: str, documento: Documento) -> list[str]:
    minusculas = texto.lower()
    prohibidos = ("secrets.", "aws-access-key-id", "aws-secret-access-key")
    return [f"{nombre}: contiene `{x}` (solo `vars.`)" for x in prohibidos if x in minusculas]


CONSTRUYE = re.compile(r"\b(npm|npx|make)\b")


def regla_npm_solo_sin_credenciales(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    for clave, trabajo in trabajos(documento).items():
        ejecutan = [p for p in pasos(trabajo) if CONSTRUYE.search(str(p.get("run", "")))]
        if ejecutan and clave == "desplegar":
            errores.append(f"{nombre}: `desplegar` no debe ejecutar npm ni make")
        if ejecutan and permisos_de(trabajo).get("id-token") == "write":
            errores.append(f"{nombre}: el job {clave} compila con id-token: write")
    return errores


def regla_versiones_y_cache(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    python = [paso for _, paso in todos_los_pasos(documento) if usa(paso, "actions/setup-python")]
    node = [paso for _, paso in todos_los_pasos(documento) if usa(paso, "actions/setup-node")]
    for paso in python:
        con = paso.get("with") or {}
        if con.get("python-version-file") != "backend/.python-version":
            errores.append(f"{nombre}: setup-python necesita `python-version-file`")
        if "python-version" in con:
            errores.append(f"{nombre}: setup-python lleva `python-version` escrito a mano")
    for paso in node:
        con = paso.get("with") or {}
        if con.get("node-version-file") != "frontend/.nvmrc":
            errores.append(f"{nombre}: setup-node necesita `node-version-file: frontend/.nvmrc`")
        if "node-version" in con:
            errores.append(f"{nombre}: setup-node lleva `node-version` escrito a mano")
    if nombre == CI:
        if not python or not node:
            errores.append(f"{nombre}: debe usar setup-python y setup-node")
        for paso in python:
            con = paso.get("with") or {}
            if con.get("cache") != "pip":
                errores.append(f"{nombre}: setup-python debe llevar `cache: pip`")
            if con.get("cache-dependency-path") != "backend/pylock.linux.toml":
                errores.append(f"{nombre}: la caché de pip depende de backend/pylock.linux.toml")
        for paso in node:
            con = paso.get("with") or {}
            if con.get("cache") != "npm":
                errores.append(f"{nombre}: setup-node debe llevar `cache: npm`")
            if con.get("cache-dependency-path") != "frontend/package-lock.json":
                errores.append(f"{nombre}: la caché de npm depende de frontend/package-lock.json")
    else:
        for paso in python + node:
            if "cache" in (paso.get("with") or {}):
                errores.append(f"{nombre}: solo ci.yml usa caché")
    if nombre == BLOQUEO and not python:
        errores.append(f"{nombre}: debe usar setup-python")
    return errores


REGLAS_GENERALES: dict[str, Regla] = {
    "sin pull_request_target ni workflow_run": regla_sin_disparadores_peligrosos,
    "sin environment": regla_sin_environment,
    "permisos": regla_permisos,
    "id-token solo en desplegar": regla_id_token,
    "acciones fijadas por SHA": regla_acciones_fijadas,
    "checkout sin credenciales": regla_checkout_sin_credenciales,
    "runner y timeout": regla_runner_y_tiempo,
    "sin expresiones en run": regla_sin_expresiones_en_run,
    "download-artifact solo con name y path": regla_download_artifact_minimo,
    "sin secretos": regla_sin_secretos,
    "npm solo fuera de desplegar": regla_npm_solo_sin_credenciales,
    "versiones y cache": regla_versiones_y_cache,
}


# ---------------------------------------------------------------------------
# Reglas de cada workflow
# ---------------------------------------------------------------------------
def regla_ci(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    disparo = disparadores(documento)
    if set(disparo) != {"pull_request", "push", "workflow_call"}:
        errores.append(f"{nombre}: solo pull_request, push y workflow_call: {set(disparo)}")
    if (disparo.get("pull_request") or {}).get("branches") != ["main"]:
        errores.append(f"{nombre}: `pull_request` debe ser hacia `branches: [main]`")
    push = disparo.get("push") or {}
    if push.get("branches-ignore") != ["main"]:
        errores.append(f"{nombre}: `push` debe llevar `branches-ignore: [main]`")
    if "tags" in push or "branches" in push:
        errores.append(f"{nombre}: `push` no debe llevar `tags` ni `branches`")
    ordenes = comandos(documento)
    for orden in (
        "make lint-backend",
        "make test-backend",
        "make contratos",
        "make lint-frontend",
        "make test-frontend",
    ):
        if orden not in ordenes:
            errores.append(f"{nombre}: falta el paso `{orden}`")
    if not re.search(r"instalar-backend\b.*BLOQUEO=pylock\.linux\.toml", ordenes):
        errores.append(f"{nombre}: debe instalar con instalar-backend BLOQUEO=pylock.linux.toml")
    return errores


def regla_harness(nombre: str, texto: str, documento: Documento) -> list[str]:
    """Mejora 04, H-13: las barreras del harness (`scripts/probar-hooks-agentes.sh`, ADR 0031)
    se prueban en cada push y PR, en un job `harness` que no se puede saltar ni ignorar."""
    trabajo = trabajos(documento).get("harness")
    if trabajo is None:
        return [f"{nombre}: falta el job `harness` que ejecuta scripts/probar-hooks-agentes.sh"]
    errores = []
    if "if" in trabajo:
        errores.append(f"{nombre}: el job `harness` no debe llevar `if` (siempre se ejecuta)")
    if trabajo.get("continue-on-error"):
        errores.append(f"{nombre}: el job `harness` no debe llevar `continue-on-error`")
    permisos = trabajo.get("permissions")
    if not isinstance(permisos, dict) or set(permisos.items()) - {("contents", "read")}:
        errores.append(f"{nombre}: `harness` solo admite `permissions: {{}}` o `contents: read`")
    lista = pasos(trabajo)
    paso = buscar(lista, ejecuta("scripts/probar-hooks-agentes.sh"))
    if paso < 0:
        errores.append(f"{nombre}: `harness` no ejecuta scripts/probar-hooks-agentes.sh")
    else:
        if lista[paso].get("continue-on-error"):
            errores.append(f"{nombre}: el paso de `harness` no debe llevar `continue-on-error`")
        if "if" in lista[paso]:
            errores.append(f"{nombre}: el paso de `harness` no debe llevar `if`")
        sitio = buscar(lista, lambda p: usa(p, "actions/checkout"))
        if not 0 <= sitio < paso:
            errores.append(f"{nombre}: `harness` necesita el checkout antes de las pruebas")
    return errores


# nombre del archivo -> (sufijo de sus variables, sufijo del otro entorno, grupo de concurrencia)
ENTORNOS = {
    STAGING: ("STAGING", "PRODUCCION", "staging"),
    PRODUCCION: ("PRODUCCION", "STAGING", "produccion"),
}
REGEX_ETIQUETA = r"v[0-9]+\.[0-9]+\.[0-9]+"


def regla_disparadores_despliegue(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    disparo = disparadores(documento)
    if set(disparo) != {"push", "workflow_dispatch"}:
        errores.append(f"{nombre}: debe tener solo push y workflow_dispatch: {set(disparo)}")
    push = disparo.get("push") or {}
    if nombre == STAGING and (push.get("branches") != ["main"] or "tags" in push):
        errores.append(f"{nombre}: `push` debe ser solo a `branches: [main]`, sin tags")
    if nombre == PRODUCCION and (push.get("tags") != ["v*"] or "branches" in push):
        errores.append(f"{nombre}: `push` debe ser solo con `tags: ['v*']`, sin branches")
    return errores


def regla_despliegue(nombre: str, texto: str, documento: Documento) -> list[str]:
    mio, otro, grupo = ENTORNOS[nombre]
    errores = []
    jobs = trabajos(documento)
    if (jobs.get("ci") or {}).get("uses") != "./.github/workflows/ci.yml":
        errores.append(f"{nombre}: el job `ci` debe usar ./.github/workflows/ci.yml")
    if "ci" not in necesita(jobs.get("construir") or {}):
        errores.append(f"{nombre}: `construir` debe necesitar `ci`")
    desplegar = jobs.get("desplegar") or {}
    if "construir" not in necesita(desplegar):
        errores.append(f"{nombre}: `desplegar` debe necesitar `construir`")
    lista = pasos(desplegar)
    posicion = buscar(lista, lambda paso: usa(paso, "aws-actions/configure-aws-credentials"))
    if posicion < 0:
        errores.append(f"{nombre}: `desplegar` no usa configure-aws-credentials")
    else:
        con = lista[posicion].get("with") or {}
        esperado = "${{ vars.AWS_ROL_ARN_" + mio + " }}"
        if con.get("role-to-assume") != esperado:
            errores.append(f"{nombre}: `role-to-assume` debe ser {esperado}")
    if nombre == STAGING:
        antes = [("la comprobación de refs/heads/main", "refs/heads/main")]
    else:
        antes = [
            ("la regex de la etiqueta vN.N.N", REGEX_ETIQUETA),
            ("`git merge-base --is-ancestor`", "merge-base --is-ancestor"),
        ]
    for descripcion, fragmento in antes:
        sitio = buscar(lista, ejecuta(fragmento))
        if sitio < 0:
            errores.append(f"{nombre}: `desplegar` no hace {descripcion}")
        elif 0 <= posicion < sitio:
            errores.append(f"{nombre}: {descripcion} debe ir antes de configure-aws-credentials")
    script = buscar(lista, ejecuta("scripts/deploy-frontend.sh"))
    if script < 0:
        errores.append(f"{nombre}: `desplegar` no ejecuta scripts/deploy-frontend.sh")
    else:
        entorno = lista[script].get("env") or {}
        for variable in ("WEB_BUCKET", "WEB_DISTRIBUCION"):
            esperado = "${{ vars." + variable + "_" + mio + " }}"
            if entorno.get(variable) != esperado:
                errores.append(f"{nombre}: el script debe recibir {variable}: {esperado}")
    if "_" + otro in texto:
        errores.append(f"{nombre}: nombra una variable `_{otro}`")
    concurrencia = desplegar.get("concurrency")
    if not isinstance(concurrencia, dict):
        errores.append(f"{nombre}: `desplegar` necesita `concurrency`")
    else:
        if concurrencia.get("group") != f"despliegue-web-{grupo}":
            errores.append(f"{nombre}: el grupo de concurrencia debe ser despliegue-web-{grupo}")
        if concurrencia.get("cancel-in-progress") is not False:
            errores.append(f"{nombre}: la concurrencia de `desplegar` no debe cancelar")
    return errores


def regla_construir_y_credenciales(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    jobs = trabajos(documento)
    construir = comandos({"jobs": {"construir": jobs.get("construir") or {}}})
    if "npm" not in construir or "build" not in construir:
        errores.append(f"{nombre}: `construir` debe ejecutar `npm run build`")
    lista = pasos(jobs.get("desplegar") or {})
    posicion = buscar(lista, lambda paso: usa(paso, "aws-actions/configure-aws-credentials"))
    if posicion >= 0:
        con = lista[posicion].get("with") or {}
        if con.get("aws-region") != "eu-south-2":
            errores.append(f"{nombre}: `aws-region` debe ser eu-south-2")
        if str(con.get("role-duration-seconds")) != "900":
            errores.append(f"{nombre}: `role-duration-seconds` debe ser 900")
    script = buscar(lista, ejecuta("scripts/deploy-frontend.sh"))
    if script >= 0:
        entorno = lista[script].get("env") or {}
        if entorno.get("AWS_PERFIL") != "":
            errores.append(f'{nombre}: el script necesita `AWS_PERFIL: ""`')
        if "WEB_DIST" not in entorno:
            errores.append(f"{nombre}: el script necesita `WEB_DIST` (el artefacto)")
    return errores


VARIABLES_VITE = ("VITE_API_URL", "VITE_COGNITO_USER_POOL_ID", "VITE_COGNITO_CLIENTE_ID")
SALE_CON_ERROR = re.compile(r"\bexit\s+[1-9]|:\?")


def regla_validar_vite(nombre: str, texto: str, documento: Documento) -> list[str]:
    """`construir` valida las tres VITE_* antes del build, recibidas por env: y sin `${{` en run."""
    lista = pasos((trabajos(documento).get("construir")) or {})
    build = buscar(lista, ejecuta("npm run build"))
    if build < 0:
        return [f"{nombre}: `construir` no ejecuta `npm run build`"]
    antes = [
        paso
        for paso in lista[:build]
        if any(variable in str(paso.get("run", "")) for variable in VARIABLES_VITE)
    ]
    if not antes:
        return [f"{nombre}: falta, antes del build, el paso que valida VITE_API_URL y las otras"]
    paso = antes[0]
    orden = str(paso.get("run", ""))
    entorno = paso.get("env") or {}
    errores = []
    for variable in VARIABLES_VITE:
        if variable not in orden:
            errores.append(f"{nombre}: el paso de validación no comprueba {variable}")
        if entorno.get(variable) != "${{ vars." + variable + " }}":
            errores.append(f"{nombre}: {variable} debe llegar al paso de validación por `env:`")
    if "${{" in orden:
        errores.append(f"{nombre}: el paso de validación lleva `${{{{` dentro de `run:`")
    if not SALE_CON_ERROR.search(orden):
        errores.append(f"{nombre}: el paso de validación debe salir con error (exit 1 o :?)")
    for fragmento in ("execute-api", "eu-south-2"):
        if fragmento not in orden:
            errores.append(f"{nombre}: la validación no comprueba el formato (falta {fragmento})")
    return errores


def regla_sin_cache_al_construir(nombre: str, texto: str, documento: Documento) -> list[str]:
    """El setup-node de `construir` lleva `package-manager-cache: false` (sin caché al publicar)."""
    lista = pasos((trabajos(documento).get("construir")) or {})
    nodos = [paso for paso in lista if usa(paso, "actions/setup-node")]
    if not nodos:
        return [f"{nombre}: `construir` no usa setup-node"]
    return [
        f"{nombre}: setup-node de `construir` necesita `package-manager-cache: false`"
        for paso in nodos
        if (paso.get("with") or {}).get("package-manager-cache") is not False
    ]


VARIABLE_ENTORNO = "VITE_ENTORNO"


def sitios_con_entorno(documento: Documento) -> list[str]:
    """Dónde declara el workflow la variable en un `env:` (arriba, en un job o en un paso)."""
    sitios = []
    if VARIABLE_ENTORNO in (documento.get("env") or {}):
        sitios.append("env: del workflow")
    for clave, trabajo in trabajos(documento).items():
        if VARIABLE_ENTORNO in (trabajo.get("env") or {}):
            sitios.append(f"env: del job {clave}")
        for posicion, paso in enumerate(pasos(trabajo), start=1):
            if VARIABLE_ENTORNO in (paso.get("env") or {}):
                sitios.append(f"env: del paso {posicion} del job {clave}")
    return sitios


def regla_entorno_de_la_web(nombre: str, texto: str, documento: Documento) -> list[str]:
    """Mejora 03, plan 5.2.4 (ADR 0033, enmienda): solo el build de staging lleva `VITE_ENTORNO`.

    Staging: `VITE_ENTORNO: staging` como literal en el `env:` del paso `npm run build` del job
    `construir`, y en ningún otro sitio. Producción y CI no la nombran (ni en un comentario): si
    falta, es producción.
    """
    if nombre != STAGING:
        if VARIABLE_ENTORNO in texto:
            return [f"{nombre}: no debe nombrar {VARIABLE_ENTORNO} (sin ella, es producción)"]
        return []
    lista = pasos(trabajos(documento).get("construir") or {})
    build = buscar(lista, ejecuta("npm run build"))
    if build < 0:
        return [f"{nombre}: `construir` no ejecuta `npm run build`"]
    errores = []
    valor = (lista[build].get("env") or {}).get(VARIABLE_ENTORNO)
    if valor != "staging":
        errores.append(
            f"{nombre}: el paso `npm run build` de `construir` necesita "
            f"`{VARIABLE_ENTORNO}: staging` literal en su env: (tiene {valor!r})"
        )
    sitios = sitios_con_entorno(documento)
    if len(sitios) != 1:  # el del build (comprobado arriba) y ninguno más
        errores.append(f"{nombre}: {VARIABLE_ENTORNO} solo va en el build; aparece en {sitios}")
    return errores


def regla_bloqueo(nombre: str, texto: str, documento: Documento) -> list[str]:
    errores = []
    disparo = disparadores(documento)
    if "workflow_dispatch" not in disparo:
        errores.append(f"{nombre}: falta `workflow_dispatch`")
    push = disparo.get("push") or {}
    rutas = [
        ".github/workflows/bloqueo-linux.yml",
        "backend/pyproject.toml",
        "backend/requirements-pip.txt",
    ]
    if sorted(push.get("paths") or []) != rutas:
        errores.append(f"{nombre}: `push.paths` debe ser exactamente {rutas}")
    if "tags" in push:
        errores.append(f"{nombre}: `push` no debe filtrar por tags")
    for clave, trabajo in trabajos(documento).items():
        if trabajo.get("permissions") != {"contents": "read"}:
            errores.append(f"{nombre}: el job {clave} debe tener solo `contents: read`")
    if "make bloquear BLOQUEO=pylock.linux.toml" not in comandos(documento):
        errores.append(f"{nombre}: falta `make bloquear BLOQUEO=pylock.linux.toml`")
    todos = [paso for _, paso in todos_los_pasos(documento)]
    subidas = [paso for paso in todos if usa(paso, "actions/upload-artifact")]
    if not any((p.get("with") or {}).get("path") == "backend/pylock.linux.toml" for p in subidas):
        errores.append(f"{nombre}: debe subir backend/pylock.linux.toml como artefacto")
    for paso in subidas:
        con = paso.get("with") or {}
        if con.get("name") != "pylock-linux" or con.get("retention-days") != 7:
            errores.append(f"{nombre}: el artefacto es `pylock-linux` con `retention-days: 7`")
    return errores


REGLAS_ESPECIFICAS: dict[str, dict[str, Regla]] = {
    CI: {
        "disparadores y pasos": regla_ci,
        "VITE_ENTORNO solo en el build de staging": regla_entorno_de_la_web,
        "job harness con las pruebas de los hooks": regla_harness,
    },
    STAGING: {
        "disparadores": regla_disparadores_despliegue,
        "jobs, ref, rol, script y concurrencia": regla_despliegue,
        "construir, region y script": regla_construir_y_credenciales,
        "validar VITE antes del build": regla_validar_vite,
        "sin cache al construir": regla_sin_cache_al_construir,
        "VITE_ENTORNO solo en el build de staging": regla_entorno_de_la_web,
    },
    PRODUCCION: {
        "disparadores": regla_disparadores_despliegue,
        "jobs, ref, rol, script y concurrencia": regla_despliegue,
        "construir, region y script": regla_construir_y_credenciales,
        "validar VITE antes del build": regla_validar_vite,
        "sin cache al construir": regla_sin_cache_al_construir,
        "VITE_ENTORNO solo en el build de staging": regla_entorno_de_la_web,
    },
    BLOQUEO: {"disparadores, permisos y artefacto": regla_bloqueo},
}

CASOS_REALES = [
    pytest.param(nombre, regla, id=f"{nombre}: {descripcion}")
    for nombre, reglas in REGLAS_ESPECIFICAS.items()
    for descripcion, regla in reglas.items()
]


# ---------------------------------------------------------------------------
# Documentos de ejemplo, válidos, para probar las reglas con casos límite
# ---------------------------------------------------------------------------
def referencia(accion: str) -> str:
    sha, etiqueta = ACCIONES[accion]
    return f"{accion}@{sha} # {etiqueta}"


def rellenar(plantilla: str, valores: dict[str, str]) -> str:
    for clave, valor in valores.items():
        plantilla = plantilla.replace(f"@{clave}@", valor)
    return plantilla


COMUN = {
    "CHECKOUT": referencia("actions/checkout"),
    "SETUP_PYTHON": referencia("actions/setup-python"),
    "SETUP_NODE": referencia("actions/setup-node"),
    "UPLOAD": referencia("actions/upload-artifact"),
    "DOWNLOAD": referencia("actions/download-artifact"),
    "CREDENCIALES": referencia("aws-actions/configure-aws-credentials"),
}

CI_YAML = rellenar(
    """\
name: ci
on:
  pull_request:
    branches: [main]
  push:
    branches-ignore: [main]
  workflow_call:
permissions: {}
jobs:
  backend:
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    permissions:
      contents: read
    steps:
      - uses: @CHECKOUT@
        with:
          persist-credentials: false
      - uses: @SETUP_PYTHON@
        with:
          python-version-file: backend/.python-version
          cache: pip
          cache-dependency-path: backend/pylock.linux.toml
      - run: make instalar-backend BLOQUEO=pylock.linux.toml
      - run: make lint-backend
      - run: make test-backend
      - run: make contratos
  frontend:
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    permissions:
      contents: read
    steps:
      - uses: @CHECKOUT@
        with:
          persist-credentials: false
      - uses: @SETUP_NODE@
        with:
          node-version-file: frontend/.nvmrc
          cache: npm
          cache-dependency-path: frontend/package-lock.json
      - run: make instalar-frontend
      - run: make lint-frontend
      - run: make test-frontend
  harness:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
    steps:
      - uses: @CHECKOUT@
        with:
          persist-credentials: false
      - run: scripts/probar-hooks-agentes.sh
""",
    COMUN,
)

BLOQUEO_YAML = rellenar(
    """\
name: bloqueo
on:
  workflow_dispatch:
  push:
    paths:
      - backend/pyproject.toml
      - backend/requirements-pip.txt
      - .github/workflows/bloqueo-linux.yml
permissions: {}
jobs:
  bloquear:
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
    steps:
      - uses: @CHECKOUT@
        with:
          persist-credentials: false
      - uses: @SETUP_PYTHON@
        with:
          python-version-file: backend/.python-version
      - run: make bloquear BLOQUEO=pylock.linux.toml
      - uses: @UPLOAD@
        with:
          name: pylock-linux
          path: backend/pylock.linux.toml
          retention-days: 7
          if-no-files-found: error
""",
    COMUN,
)

DESPLIEGUE = """\
name: despliegue @ENTORNO@
on:
@DISPARO@
  workflow_dispatch:
permissions: {}
jobs:
  ci:
    uses: ./.github/workflows/ci.yml
    permissions:
      contents: read
  construir:
    needs: ci
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    permissions:
      contents: read
    steps:
      - uses: @CHECKOUT@
        with:
          persist-credentials: false
      - uses: @SETUP_NODE@
        with:
          node-version-file: frontend/.nvmrc
          package-manager-cache: false
      - run: npm ci
        working-directory: frontend
@VALIDAR@
      - run: npm run build
        working-directory: frontend@ENV_BUILD@
  desplegar:
    needs: construir
    runs-on: ubuntu-24.04
    timeout-minutes: 10
    permissions:
      contents: read
      id-token: write
    concurrency:
      group: despliegue-web-@ENTORNO@
      cancel-in-progress: false
    steps:
@ANTES@
      - uses: @DOWNLOAD@
        with:
          name: web-dist
          path: web-dist
      - uses: @CREDENCIALES@
        with:
          role-to-assume: ${{ vars.AWS_ROL_ARN_@MAYUS@ }}
          aws-region: eu-south-2
          role-duration-seconds: 900
      - run: scripts/deploy-frontend.sh
        env:
          WEB_BUCKET: ${{ vars.WEB_BUCKET_@MAYUS@ }}
          WEB_DISTRIBUCION: ${{ vars.WEB_DISTRIBUCION_@MAYUS@ }}
          WEB_DIST: web-dist
          AWS_PERFIL: ""
"""

DISPARO_STAGING = "  push:\n    branches: [main]"
DISPARO_PRODUCCION = "  push:\n    tags: ['v*']"
COMPROBAR_MAIN = '      - run: test "$GITHUB_REF" = refs/heads/main'
COMPROBAR_ETIQUETA = (
    r"""      - run: '[[ "$GITHUB_REF" =~ ^refs/tags/v[0-9]+\.[0-9]+\.[0-9]+$ ]]'"""
    + """
      - run: |
          git fetch origin main
          git merge-base --is-ancestor "$GITHUB_SHA" origin/main"""
)
CREDENCIALES = """\
      - uses: @CREDENCIALES@
        with:
          role-to-assume: ${{ vars.AWS_ROL_ARN_@MAYUS@ }}
          aws-region: eu-south-2
          role-duration-seconds: 900
"""


PASO_VALIDAR = (
    "      - name: Validar la configuración de la web\n"
    "        env:\n"
    "          VITE_API_URL: ${{ vars.VITE_API_URL }}\n"
    "          VITE_COGNITO_USER_POOL_ID: ${{ vars.VITE_COGNITO_USER_POOL_ID }}\n"
    "          VITE_COGNITO_CLIENTE_ID: ${{ vars.VITE_COGNITO_CLIENTE_ID }}\n"
    "        run: |\n"
    '          fallar() { echo "$1 no es válida." >&2; exit 1; }\n'
    r'          [[ "$VITE_API_URL" =~ '
    r"^https://[a-z0-9]+\.execute-api\.eu-south-2\.amazonaws\.com$ ]]"
    " || fallar VITE_API_URL\n"
    r'          [[ "$VITE_COGNITO_USER_POOL_ID" =~ ^eu-south-2_[A-Za-z0-9]+$ ]]'
    " || fallar VITE_COGNITO_USER_POOL_ID\n"
    r'          [[ "$VITE_COGNITO_CLIENTE_ID" =~ ^[a-z0-9]{20,32}$ ]]'
    " || fallar VITE_COGNITO_CLIENTE_ID"
)
PASO_COMPILAR = "      - run: npm run build\n        working-directory: frontend\n"
# Solo el build de staging lleva la variable, como literal (mejora 03, plan 5.2.4).
ENV_BUILD_STAGING = "\n        env:\n          VITE_ENTORNO: staging"


def despliegue_yaml(entorno: str, credenciales_primero: bool = False) -> str:
    staging = entorno == "staging"
    texto = DESPLIEGUE
    if credenciales_primero:
        texto = texto.replace(CREDENCIALES, "")
        texto = texto.replace("@ANTES@\n", CREDENCIALES + "@ANTES@\n")
    return rellenar(
        texto,
        {
            **COMUN,
            "VALIDAR": PASO_VALIDAR,
            "ENTORNO": entorno,
            "MAYUS": entorno.upper(),
            "DISPARO": DISPARO_STAGING if staging else DISPARO_PRODUCCION,
            "ANTES": COMPROBAR_MAIN if staging else COMPROBAR_ETIQUETA,
            "ENV_BUILD": ENV_BUILD_STAGING if staging else "",
        },
    )


BASES: dict[str, str] = {
    CI: CI_YAML,
    STAGING: despliegue_yaml("staging"),
    PRODUCCION: despliegue_yaml("produccion"),
    BLOQUEO: BLOQUEO_YAML,
}


def errores_de(regla: Regla, texto: str, nombre: str) -> list[str]:
    _, documento = cargar(texto, nombre)
    return regla(nombre, texto, documento)


def mutar(nombre: str, antes: str, despues: str) -> str:
    base = BASES[nombre]
    assert antes in base, f"el caso límite no aplica: {antes!r} no está en el ejemplo de {nombre}"
    return base.replace(antes, despues, 1)


# ---------------------------------------------------------------------------
# Tests sobre los archivos reales
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("nombre", NOMBRES)
def test_el_workflow_existe_y_se_lee(nombre: str) -> None:
    leer(nombre)


@pytest.mark.parametrize("regla", REGLAS_GENERALES.values(), ids=list(REGLAS_GENERALES))
def test_regla_general_en_los_workflows_reales(regla: Regla) -> None:
    errores: list[str] = []
    for nombre in NOMBRES:
        texto, documento = leer(nombre)
        errores += regla(nombre, texto, documento)
    assert not errores, "\n".join(errores)


@pytest.mark.parametrize(("nombre", "regla"), CASOS_REALES)
def test_regla_especifica_en_el_workflow_real(nombre: str, regla: Regla) -> None:
    texto, documento = leer(nombre)
    errores = regla(nombre, texto, documento)
    assert not errores, "\n".join(errores)


# ---------------------------------------------------------------------------
# Las reglas se comprueban a sí mismas: el ejemplo válido pasa y cada mutación falla
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("nombre", NOMBRES)
def test_los_ejemplos_validos_pasan_todas_las_reglas(nombre: str) -> None:
    errores: list[str] = []
    reglas = [*REGLAS_GENERALES.values(), *REGLAS_ESPECIFICAS[nombre].values()]
    for regla in reglas:
        errores += errores_de(regla, BASES[nombre], nombre)
    assert not errores, "el ejemplo válido de la prueba no es válido:\n" + "\n".join(errores)


def sha_de(accion: str) -> str:
    return ACCIONES[accion][0]


CHECKOUT_SHA = sha_de("actions/checkout")
CHECKOUT_TAG = ACCIONES["actions/checkout"][1]
CHECKOUT_LINEA = f"actions/checkout@{CHECKOUT_SHA} # {CHECKOUT_TAG}"

MUTACIONES_GENERALES = [
    pytest.param(
        regla_acciones_fijadas,
        CHECKOUT_LINEA,
        f"actions/checkout@{CHECKOUT_SHA[:-1]} # {CHECKOUT_TAG}",
        id="SHA de 39 caracteres",
    ),
    pytest.param(
        regla_acciones_fijadas,
        CHECKOUT_LINEA,
        f"actions/checkout@v7 # {CHECKOUT_TAG}",
        id="@v7",
    ),
    pytest.param(
        regla_acciones_fijadas,
        CHECKOUT_LINEA,
        f"actions/checkout@main # {CHECKOUT_TAG}",
        id="@main",
    ),
    pytest.param(
        regla_acciones_fijadas,
        CHECKOUT_LINEA,
        f"actions/checkout@{'a' * 40} # {CHECKOUT_TAG}",
        id="otro SHA de 40 caracteres",
    ),
    pytest.param(
        regla_acciones_fijadas,
        CHECKOUT_LINEA,
        f"actions/checkout@{CHECKOUT_SHA} # v6.0.0",
        id="etiqueta del comentario que no corresponde",
    ),
    pytest.param(
        regla_acciones_fijadas,
        CHECKOUT_LINEA,
        f"actions/checkout@{CHECKOUT_SHA}",
        id="sin comentario con la etiqueta",
    ),
    pytest.param(
        regla_acciones_fijadas,
        CHECKOUT_LINEA,
        f"actions/cache@{CHECKOUT_SHA} # {CHECKOUT_TAG}",
        id="acción fuera de la lista blanca",
    ),
    pytest.param(
        regla_sin_disparadores_peligrosos,
        "on:\n  push:",
        "on:\n  pull_request_target:\n  push:",
        id="pull_request_target",
    ),
    pytest.param(
        regla_sin_disparadores_peligrosos,
        "on:\n  push:",
        "on:\n  workflow_run:\n  push:",
        id="workflow_run",
    ),
    pytest.param(
        regla_sin_environment,
        "    timeout-minutes: 10\n",
        "    timeout-minutes: 10\n    environment: staging\n",
        id="environment en un job",
    ),
    pytest.param(
        regla_sin_environment,
        "permissions: {}\n",
        "permissions: {}\nenvironment: staging\n",
        id="environment arriba",
    ),
    pytest.param(regla_permisos, "permissions: {}\n", "permissions: write-all\n", id="write-all"),
    pytest.param(regla_permisos, "permissions: {}\n", "permissions: read-all\n", id="read-all"),
    pytest.param(
        regla_permisos,
        "permissions: {}\n",
        "permissions:\n  contents: read\n",
        id="permissions arriba no vacío",
    ),
    pytest.param(
        regla_permisos,
        "      contents: read\n      id-token: write",
        "      contents: write\n      id-token: write",
        id="contents: write en un job",
    ),
    pytest.param(
        regla_id_token,
        "      contents: read\n    steps:",
        "      contents: read\n      id-token: write\n    steps:",
        id="id-token en construir",
    ),
    pytest.param(
        regla_id_token,
        "      contents: read\n      id-token: write\n",
        "      contents: read\n",
        id="desplegar sin id-token",
    ),
    pytest.param(
        regla_checkout_sin_credenciales,
        "persist-credentials: false",
        "persist-credentials: true",
        id="persist-credentials: true",
    ),
    pytest.param(
        regla_runner_y_tiempo,
        "    runs-on: ubuntu-24.04",
        "    runs-on: ubuntu-latest",
        id="ubuntu-latest",
    ),
    pytest.param(
        regla_runner_y_tiempo,
        "timeout-minutes: 20",
        "timeout-minutes: 30",
        id="timeout de 30 minutos",
    ),
    pytest.param(
        regla_runner_y_tiempo,
        "    timeout-minutes: 20\n",
        "",
        id="sin timeout",
    ),
    pytest.param(
        regla_sin_expresiones_en_run,
        "      - run: npm run build\n",
        '      - run: echo "${{ github.event.pull_request.title }}"\n',
        id="github.event en run",
    ),
    pytest.param(
        regla_sin_expresiones_en_run,
        "      - run: npm run build\n",
        '      - run: echo "${{ github.head_ref }}"\n',
        id="github.head_ref en run",
    ),
    pytest.param(
        regla_sin_expresiones_en_run,
        "      - run: npm run build\n",
        '      - run: echo "${{ inputs.etiqueta }}"\n',
        id="inputs en run",
    ),
    pytest.param(
        regla_sin_expresiones_en_run,
        "      - run: npm run build\n",
        '      - run: echo "${{ vars.WEB_BUCKET_STAGING }}"\n',
        id="vars en run",
    ),
    pytest.param(
        regla_sin_expresiones_en_run,
        "      - run: npm run build\n",
        '      - run: echo "${{ github.ref_name }}"\n',
        id="github.ref_name en run",
    ),
    pytest.param(
        regla_sin_expresiones_en_run,
        "      - run: npm run build\n",
        '      - run: echo "${{ github.sha }}"\n',
        id="github.sha en run",
    ),
    pytest.param(
        regla_sin_expresiones_en_run,
        "      - run: npm run build\n",
        '      - run: |\n          echo uno\n          echo "${{ github.sha }}"\n',
        id="github.sha en un run de varias líneas",
    ),
    pytest.param(
        regla_download_artifact_minimo,
        "          path: web-dist\n",
        "          path: web-dist\n          run-id: 123456\n",
        id="download-artifact con run-id",
    ),
    pytest.param(
        regla_download_artifact_minimo,
        "          path: web-dist\n",
        "          path: web-dist\n          github-token: ${{ vars.TOKEN }}\n",
        id="download-artifact con github-token",
    ),
    pytest.param(
        regla_download_artifact_minimo,
        "          path: web-dist\n",
        "          path: web-dist\n          repository: otro/repositorio\n",
        id="download-artifact con repository",
    ),
    pytest.param(
        regla_download_artifact_minimo,
        "          path: web-dist\n",
        "          path: web-dist\n          pattern: web-*\n",
        id="download-artifact con pattern",
    ),
    pytest.param(
        regla_download_artifact_minimo,
        "          name: web-dist\n          path: web-dist\n",
        "          path: web-dist\n",
        id="download-artifact sin name",
    ),
    pytest.param(
        regla_sin_secretos,
        "      - run: npm run build\n",
        "      - run: echo ${{ secrets.TOKEN }}\n",
        id="secrets.",
    ),
    pytest.param(
        regla_sin_secretos,
        "name: despliegue",
        "# aws-access-key-id: x\nname: despliegue",
        id="aws-access-key-id",
    ),
    pytest.param(
        regla_sin_secretos,
        "name: despliegue",
        "# aws-secret-access-key: x\nname: despliegue",
        id="aws-secret-access-key",
    ),
    pytest.param(
        regla_npm_solo_sin_credenciales,
        "      - run: scripts/deploy-frontend.sh\n",
        "      - run: npm run build\n      - run: scripts/deploy-frontend.sh\n",
        id="npm en desplegar",
    ),
    pytest.param(
        regla_npm_solo_sin_credenciales,
        "      - run: scripts/deploy-frontend.sh\n",
        "      - run: make instalar-frontend\n      - run: scripts/deploy-frontend.sh\n",
        id="make en desplegar",
    ),
    pytest.param(
        regla_versiones_y_cache,
        "node-version-file: frontend/.nvmrc",
        "node-version: 24",
        id="node-version escrito a mano",
    ),
    pytest.param(
        regla_versiones_y_cache,
        "node-version-file: frontend/.nvmrc",
        "node-version-file: frontend/.nvmrc\n          cache: npm",
        id="caché fuera de ci.yml",
    ),
]


@pytest.mark.parametrize(("regla", "antes", "despues"), MUTACIONES_GENERALES)
def test_las_reglas_generales_detectan_el_caso_limite(
    regla: Regla, antes: str, despues: str
) -> None:
    texto = mutar(STAGING, antes, despues)
    assert errores_de(regla, texto, STAGING), "la regla no ha detectado el caso límite"


def test_el_id_token_en_ci_o_en_bloqueo_se_detecta() -> None:
    for nombre in (CI, BLOQUEO):
        permisos = "      contents: read\n"
        if nombre == CI:
            permisos = "      contents: read\n    steps:"
        añadido = permisos.replace("contents: read\n", "contents: read\n      id-token: write\n")
        texto = mutar(nombre, permisos, añadido)
        assert errores_de(regla_id_token, texto, nombre), f"{nombre} con id-token no falla"


def test_la_cache_de_ci_es_obligatoria() -> None:
    texto = mutar(CI, "          cache: pip\n", "")
    assert errores_de(regla_versiones_y_cache, texto, CI)


MUTACIONES_ESPECIFICAS = [
    pytest.param(CI, regla_ci, "    branches-ignore: [main]\n", "", id="ci: sin branches-ignore"),
    pytest.param(
        CI,
        regla_ci,
        "    branches-ignore: [main]\n",
        "    branches-ignore: [main]\n    tags: ['v*']\n",
        id="ci: push con tags",
    ),
    pytest.param(CI, regla_ci, "  workflow_call:\n", "", id="ci: sin workflow_call"),
    pytest.param(
        CI, regla_harness, "  harness:\n", "  arnes:\n", id="ci: sin el job harness (otro nombre)"
    ),
    pytest.param(
        CI,
        regla_harness,
        "      - run: scripts/probar-hooks-agentes.sh\n",
        "      - run: echo hecho\n",
        id="ci: harness sin ejecutar el script",
    ),
    pytest.param(
        CI,
        regla_harness,
        "  harness:\n    runs-on: ubuntu-24.04\n",
        "  harness:\n    if: github.ref == 'refs/heads/main'\n    runs-on: ubuntu-24.04\n",
        id="ci: harness condicionado con if",
    ),
    pytest.param(
        CI,
        regla_harness,
        "      - run: scripts/probar-hooks-agentes.sh\n",
        "      - run: scripts/probar-hooks-agentes.sh\n        continue-on-error: true\n",
        id="ci: harness con continue-on-error en el paso",
    ),
    pytest.param(
        CI,
        regla_harness,
        "    timeout-minutes: 10\n    permissions:\n      contents: read\n",
        "    timeout-minutes: 10\n    continue-on-error: true\n    permissions:\n"
        "      contents: read\n",
        id="ci: harness con continue-on-error en el job",
    ),
    pytest.param(
        CI,
        regla_harness,
        "    timeout-minutes: 10\n    permissions:\n      contents: read\n",
        "    timeout-minutes: 10\n    permissions:\n      contents: write\n",
        id="ci: harness con contents: write",
    ),
    pytest.param(
        CI,
        regla_harness,
        f"    steps:\n      - uses: {CHECKOUT_LINEA}\n        with:\n"
        "          persist-credentials: false\n      - run: scripts/probar-hooks-agentes.sh\n",
        "    steps:\n      - run: scripts/probar-hooks-agentes.sh\n",
        id="ci: harness sin checkout",
    ),
    pytest.param(CI, regla_ci, "      - run: make contratos\n", "", id="ci: sin make contratos"),
    pytest.param(
        CI,
        regla_ci,
        "make instalar-backend BLOQUEO=pylock.linux.toml",
        "make instalar-backend",
        id="ci: sin BLOQUEO=pylock.linux.toml",
    ),
    pytest.param(
        STAGING,
        regla_disparadores_despliegue,
        "    branches: [main]",
        "    branches: [main]\n    tags: ['v*']",
        id="staging: push con tags",
    ),
    pytest.param(
        STAGING,
        regla_disparadores_despliegue,
        "    branches: [main]",
        "    branches: ['**']",
        id="staging: push a cualquier rama",
    ),
    pytest.param(
        STAGING,
        regla_despliegue,
        "    needs: ci\n",
        "",
        id="staging: construir no necesita ci",
    ),
    pytest.param(
        STAGING,
        regla_despliegue,
        "uses: ./.github/workflows/ci.yml",
        "uses: ./.github/workflows/otro.yml",
        id="staging: ci reutiliza otro workflow",
    ),
    pytest.param(
        STAGING,
        regla_despliegue,
        COMPROBAR_MAIN + "\n",
        "",
        id="staging: sin comprobar refs/heads/main",
    ),
    pytest.param(
        STAGING,
        regla_despliegue,
        "AWS_ROL_ARN_STAGING",
        "AWS_ROL_ARN_PRODUCCION",
        id="staging: rol de producción",
    ),
    pytest.param(
        STAGING,
        regla_despliegue,
        "WEB_BUCKET: ${{ vars.WEB_BUCKET_STAGING }}",
        "WEB_BUCKET: ${{ vars.WEB_BUCKET_PRODUCCION }}",
        id="staging: bucket de producción",
    ),
    pytest.param(
        STAGING,
        regla_despliegue,
        "cancel-in-progress: false",
        "cancel-in-progress: true",
        id="staging: la concurrencia cancela",
    ),
    pytest.param(
        STAGING,
        regla_despliegue,
        "group: despliegue-web-staging",
        "group: despliegue-web-produccion",
        id="staging: grupo de concurrencia de producción",
    ),
    pytest.param(
        STAGING,
        regla_construir_y_credenciales,
        "aws-region: eu-south-2",
        "aws-region: eu-west-1",
        id="staging: otra región",
    ),
    pytest.param(
        STAGING,
        regla_construir_y_credenciales,
        "role-duration-seconds: 900",
        "role-duration-seconds: 3600",
        id="staging: sesión de 3600 s",
    ),
    pytest.param(
        STAGING,
        regla_construir_y_credenciales,
        '          AWS_PERFIL: ""\n',
        "",
        id="staging: sin AWS_PERFIL vacío",
    ),
    pytest.param(
        STAGING,
        regla_construir_y_credenciales,
        "          WEB_DIST: web-dist\n",
        "",
        id="staging: sin WEB_DIST",
    ),
    pytest.param(
        PRODUCCION,
        regla_disparadores_despliegue,
        "    tags: ['v*']",
        "    tags: ['v*']\n    branches: [main]",
        id="produccion: push con branches",
    ),
    pytest.param(
        PRODUCCION,
        regla_disparadores_despliegue,
        "    tags: ['v*']",
        "    tags: ['*']",
        id="produccion: todas las etiquetas",
    ),
    pytest.param(
        PRODUCCION,
        regla_despliegue,
        REGEX_ETIQUETA,
        "v",
        id="produccion: sin regex de vN.N.N",
    ),
    pytest.param(
        PRODUCCION,
        regla_despliegue,
        "git merge-base --is-ancestor",
        "git log",
        id="produccion: sin merge-base --is-ancestor",
    ),
    pytest.param(
        PRODUCCION,
        regla_despliegue,
        "AWS_ROL_ARN_PRODUCCION",
        "AWS_ROL_ARN_STAGING",
        id="produccion: rol de staging",
    ),
    pytest.param(
        PRODUCCION,
        regla_despliegue,
        "WEB_DISTRIBUCION: ${{ vars.WEB_DISTRIBUCION_PRODUCCION }}",
        "WEB_DISTRIBUCION: ${{ vars.WEB_DISTRIBUCION_STAGING }}",
        id="produccion: distribución de staging",
    ),
    pytest.param(
        PRODUCCION,
        regla_despliegue,
        "group: despliegue-web-produccion",
        "group: despliegue-web-staging",
        id="produccion: misma concurrencia que staging",
    ),
    pytest.param(
        STAGING,
        regla_entorno_de_la_web,
        ENV_BUILD_STAGING,
        "",
        id="staging: el build sin VITE_ENTORNO",
    ),
    pytest.param(
        STAGING,
        regla_entorno_de_la_web,
        "VITE_ENTORNO: staging",
        "VITE_ENTORNO: ${{ vars.VITE_ENTORNO }}",
        id="staging: VITE_ENTORNO desde vars, no literal",
    ),
    pytest.param(
        STAGING,
        regla_entorno_de_la_web,
        "VITE_ENTORNO: staging",
        "VITE_ENTORNO: produccion",
        id="staging: VITE_ENTORNO con otro valor",
    ),
    pytest.param(
        STAGING,
        regla_entorno_de_la_web,
        "VITE_ENTORNO: staging",
        "VITE_ENTORNO: Staging",
        id="staging: VITE_ENTORNO con mayúscula",
    ),
    pytest.param(
        STAGING,
        regla_entorno_de_la_web,
        "          WEB_DIST: web-dist\n",
        "          WEB_DIST: web-dist\n          VITE_ENTORNO: staging\n",
        id="staging: la variable también en el paso del script de despliegue",
    ),
    pytest.param(
        STAGING,
        regla_entorno_de_la_web,
        "permissions: {}\njobs:",
        "permissions: {}\nenv:\n  VITE_ENTORNO: staging\njobs:",
        id="staging: la variable también a nivel del workflow",
    ),
    pytest.param(
        STAGING,
        regla_entorno_de_la_web,
        "  desplegar:\n    needs: construir\n",
        "  desplegar:\n    needs: construir\n    env:\n      VITE_ENTORNO: staging\n",
        id="staging: la variable también en el job desplegar",
    ),
    pytest.param(
        PRODUCCION,
        regla_entorno_de_la_web,
        "        working-directory: frontend\n  desplegar:",
        "        working-directory: frontend\n        env:\n          VITE_ENTORNO: staging\n"
        "  desplegar:",
        id="produccion: el build con VITE_ENTORNO",
    ),
    pytest.param(
        PRODUCCION,
        regla_entorno_de_la_web,
        "name: despliegue produccion",
        "# VITE_ENTORNO no se usa aquí\nname: despliegue produccion",
        id="produccion: nombrarla aunque sea en un comentario",
    ),
    pytest.param(
        CI,
        regla_entorno_de_la_web,
        "      - run: make lint-frontend\n",
        "      - run: make lint-frontend\n        env:\n          VITE_ENTORNO: staging\n",
        id="ci: la variable en un paso",
    ),
    pytest.param(
        CI,
        regla_entorno_de_la_web,
        "name: ci",
        "# VITE_ENTORNO\nname: ci",
        id="ci: nombrarla aunque sea en un comentario",
    ),
    pytest.param(
        BLOQUEO,
        regla_bloqueo,
        "      - backend/requirements-pip.txt\n",
        "",
        id="bloqueo: falta una ruta",
    ),
    pytest.param(
        BLOQUEO,
        regla_bloqueo,
        "      - backend/requirements-pip.txt\n",
        "      - backend/requirements-pip.txt\n      - Makefile\n",
        id="bloqueo: una ruta de más",
    ),
    pytest.param(BLOQUEO, regla_bloqueo, "  workflow_dispatch:\n", "", id="bloqueo: sin dispatch"),
    pytest.param(
        BLOQUEO,
        regla_bloqueo,
        "      contents: read\n",
        "      contents: write\n",
        id="bloqueo: contents: write",
    ),
    pytest.param(
        BLOQUEO,
        regla_bloqueo,
        "make bloquear BLOQUEO=pylock.linux.toml",
        "make bloquear",
        id="bloqueo: sin BLOQUEO=pylock.linux.toml",
    ),
    pytest.param(
        BLOQUEO,
        regla_bloqueo,
        "path: backend/pylock.linux.toml",
        "path: backend/pylock.toml",
        id="bloqueo: sube otro archivo",
    ),
    pytest.param(
        BLOQUEO,
        regla_bloqueo,
        "retention-days: 7",
        "retention-days: 90",
        id="bloqueo: retención de 90 días",
    ),
]


CLIENTE_ENV = "          VITE_COGNITO_CLIENTE_ID: ${{ vars.VITE_COGNITO_CLIENTE_ID }}\n"
CLIENTE_COMPROBACION = (
    r'          [[ "$VITE_COGNITO_CLIENTE_ID" =~ ^[a-z0-9]{20,32}$ ]]'
    " || fallar VITE_COGNITO_CLIENTE_ID"
)

MUTACIONES_DE_LOS_DOS_DESPLIEGUES = [
    (
        regla_validar_vite,
        PASO_VALIDAR + "\n",
        "",
        "sin el paso de validación",
    ),
    (
        regla_validar_vite,
        PASO_VALIDAR + "\n" + PASO_COMPILAR,
        PASO_COMPILAR + PASO_VALIDAR + "\n",
        "validación después del build",
    ),
    (
        regla_validar_vite,
        CLIENTE_ENV,
        "",
        "una variable sin llegar por env",
    ),
    (
        regla_validar_vite,
        "\n" + CLIENTE_COMPROBACION,
        "",
        "una variable sin comprobar",
    ),
    (
        regla_validar_vite,
        "exit 1",
        "return 0",
        "la validación no sale con error",
    ),
    (
        regla_validar_vite,
        "execute-api",
        "lambda-url",
        "la validación no comprueba el formato de la URL",
    ),
    (
        regla_validar_vite,
        "run: |\n          fallar() {",
        'run: |\n          echo "${{ vars.VITE_API_URL }}"\n          fallar() {',
        "expresión dentro de run en la validación",
    ),
    (
        regla_sin_cache_al_construir,
        "          package-manager-cache: false\n",
        "",
        "sin package-manager-cache",
    ),
    (
        regla_sin_cache_al_construir,
        "package-manager-cache: false",
        "package-manager-cache: true",
        "package-manager-cache: true",
    ),
]


@pytest.mark.parametrize("nombre", [STAGING, PRODUCCION])
@pytest.mark.parametrize(
    ("regla", "antes", "despues"),
    [pytest.param(r, a, d, id=i) for r, a, d, i in MUTACIONES_DE_LOS_DOS_DESPLIEGUES],
)
def test_los_dos_despliegues_detectan_el_caso_limite(
    nombre: str, regla: Regla, antes: str, despues: str
) -> None:
    texto = mutar(nombre, antes, despues)
    assert errores_de(regla, texto, nombre), "la regla no ha detectado el caso límite"


@pytest.mark.parametrize(("nombre", "regla", "antes", "despues"), MUTACIONES_ESPECIFICAS)
def test_las_reglas_de_cada_workflow_detectan_el_caso_limite(
    nombre: str, regla: Regla, antes: str, despues: str
) -> None:
    texto = mutar(nombre, antes, despues)
    assert errores_de(regla, texto, nombre), "la regla no ha detectado el caso límite"


@pytest.mark.parametrize("entorno", [STAGING, PRODUCCION])
def test_pedir_credenciales_antes_de_comprobar_la_ref_se_detecta(entorno: str) -> None:
    texto = despliegue_yaml(entorno.removeprefix("cd-").removesuffix(".yml"), True)
    assert errores_de(regla_despliegue, texto, entorno), "no detecta las credenciales antes"
