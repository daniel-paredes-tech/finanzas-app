"""El CORS de la API y de los dos buckets admite la web de producción y la de staging (ADR 0033).

Los JSON de infra/ son el estado deseado y `scripts/cors-desarrollo.sh` los lee. El script se
ejecuta con un `aws` falso delante en el PATH que registra sus argumentos y copia los archivos
`file://` que recibe. Ningún test llama a AWS ni a la red.
"""

import copy
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[3]
INFRA = RAIZ / "infra"

PRODUCCION = "https://d2p2v3xreq3qqe.cloudfront.net"
LOCAL = "http://localhost:5173"
STAGING_DE_PRUEBA = "https://e2eprueba0001.cloudfront.net"
ORIGEN_STAGING = re.compile(r"^https://([a-z0-9]+|<DOMINIO_STAGING>)\.cloudfront\.net$")
BUCKETS = {
    "finanzas-importaciones-48109cfd": "importaciones",
    "finanzas-tickets-340cec2e": "tickets",
}


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------
def leer_json(ruta: Path) -> dict[str, Any]:
    if not ruta.is_file():
        pytest.fail(f"Falta el archivo {ruta.name} en {ruta.parent.name}/")
    datos: dict[str, Any] = json.loads(ruta.read_text(encoding="utf-8"))
    return datos


def cors_api() -> dict[str, Any]:
    ruta = INFRA / "apigateway" / "cors.json"
    if not ruta.is_file():
        pytest.fail("Falta infra/apigateway/cors.json: el implementador debe crearlo")
    return leer_json(ruta)


def cors_s3(carpeta: str) -> dict[str, Any]:
    return leer_json(INFRA / "s3" / carpeta / "cors.json")


def origenes_del_repositorio() -> list[str]:
    origenes: list[str] = cors_api()["AllowOrigins"]
    return origenes


# ---------------------------------------------------------------------------
# Validaciones
# ---------------------------------------------------------------------------
def errores_origen_staging(origen: str) -> list[str]:
    errores = []
    if not ORIGEN_STAGING.match(origen):
        errores.append(f"el origen de staging debe ser https://<dominio>.cloudfront.net: {origen}")
    if origen == PRODUCCION:
        errores.append("el segundo origen no puede ser el de producción")
    return errores


def errores_origenes(origenes: list[str]) -> list[str]:
    errores = []
    if len(origenes) != 2 or origenes[0] != PRODUCCION:
        errores.append(f"los orígenes deben ser [producción, staging], no {origenes}")
    if len(origenes) == 2:
        errores += errores_origen_staging(origenes[1])
    for origen in origenes:
        if "*" in origen or "localhost" in origen:
            errores.append(f"origen no permitido en el estado normal: {origen}")
    return errores


def errores_cors_s3(documento: dict[str, Any], origenes: list[str]) -> list[str]:
    reglas = documento.get("CORSRules")
    if not isinstance(reglas, list) or len(reglas) != 1:
        return ["CORSRules debe tener exactamente una regla"]
    regla = reglas[0]
    errores = []
    if regla.get("AllowedOrigins") != origenes:
        errores.append(f"AllowedOrigins debe ser {origenes}, no {regla.get('AllowedOrigins')}")
    if regla.get("AllowedMethods") != ["POST"]:
        errores.append("AllowedMethods debe ser exactamente [POST]")
    if regla.get("AllowedHeaders") != ["*"]:
        errores.append("AllowedHeaders debe ser exactamente [*]")
    if regla.get("MaxAgeSeconds") != 3000:
        errores.append("MaxAgeSeconds debe ser 3000")
    return errores


def errores_cors_api(documento: dict[str, Any], origenes: list[str]) -> list[str]:
    errores = []
    if documento.get("AllowOrigins") != origenes:
        errores.append(f"AllowOrigins debe ser {origenes}, no {documento.get('AllowOrigins')}")
    esperadas = {
        "AllowHeaders": ["authorization", "content-type", "idempotency-key", "if-match"],
        "AllowMethods": ["DELETE", "GET", "POST", "PUT"],
        "ExposeHeaders": ["etag", "location"],
    }
    for clave, valor in esperadas.items():
        if sorted(documento.get(clave) or []) != valor:
            errores.append(f"{clave} debe ser exactamente {valor}, no {documento.get(clave)}")
    if documento.get("MaxAge") != 300:
        errores.append("MaxAge debe ser 300")
    if "*" in json.dumps(documento.get("AllowOrigins")):
        errores.append("AllowOrigins no puede llevar *")
    return errores


EJEMPLO = [PRODUCCION, "https://abc123def.cloudfront.net"]

S3_BASE: dict[str, Any] = {
    "CORSRules": [
        {
            "AllowedOrigins": EJEMPLO,
            "AllowedMethods": ["POST"],
            "AllowedHeaders": ["*"],
            "MaxAgeSeconds": 3000,
        }
    ]
}

API_BASE: dict[str, Any] = {
    "AllowOrigins": EJEMPLO,
    "AllowHeaders": ["authorization", "content-type", "idempotency-key", "if-match"],
    "AllowMethods": ["GET", "POST", "PUT", "DELETE"],
    "ExposeHeaders": ["etag", "location"],
    "MaxAge": 300,
}


def cambiar_regla(**cambios: Any) -> dict[str, Any]:
    copia = copy.deepcopy(S3_BASE)
    copia["CORSRules"][0].update(cambios)
    return copia


def cambiar_api(**cambios: Any) -> dict[str, Any]:
    copia = copy.deepcopy(API_BASE)
    copia.update(cambios)
    return copia


# ---------------------------------------------------------------------------
# Los JSON de infra/
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("carpeta", sorted(BUCKETS.values()))
def test_el_cors_de_los_buckets_admite_produccion_y_staging(carpeta: str) -> None:
    errores = errores_cors_s3(cors_s3(carpeta), origenes_del_repositorio())
    assert not errores, f"infra/s3/{carpeta}/cors.json:\n" + "\n".join(errores)


def test_el_cors_de_la_api_es_el_estado_real_mas_staging() -> None:
    errores = errores_cors_api(cors_api(), origenes_del_repositorio())
    assert not errores, "infra/apigateway/cors.json:\n" + "\n".join(errores)


def test_los_origenes_son_produccion_y_staging_sin_barra_final() -> None:
    errores = errores_origenes(origenes_del_repositorio())
    assert not errores, "\n".join(errores)


@pytest.mark.parametrize("carpeta", sorted(BUCKETS.values()))
def test_los_buckets_y_la_api_comparten_los_mismos_origenes(carpeta: str) -> None:
    de_la_api = origenes_del_repositorio()
    de_el_bucket = cors_s3(carpeta)["CORSRules"][0]["AllowedOrigins"]
    assert de_el_bucket == de_la_api, f"infra/s3/{carpeta}/cors.json difiere del de la API"


# ---------------------------------------------------------------------------
# Casos límite de las validaciones
# ---------------------------------------------------------------------------
def test_los_ejemplos_validos_pasan() -> None:
    assert errores_cors_s3(S3_BASE, EJEMPLO) == []
    assert errores_cors_api(API_BASE, EJEMPLO) == []
    assert errores_origenes(EJEMPLO) == []


@pytest.mark.parametrize(
    "documento",
    [
        pytest.param(cambiar_regla(AllowedOrigins=[PRODUCCION]), id="solo producción"),
        pytest.param(cambiar_regla(AllowedOrigins=[EJEMPLO[1], PRODUCCION]), id="orden cambiado"),
        pytest.param(cambiar_regla(AllowedOrigins=[*EJEMPLO, LOCAL]), id="con localhost"),
        pytest.param(cambiar_regla(AllowedOrigins=["*"]), id="origen *"),
        pytest.param(cambiar_regla(AllowedMethods=["POST", "PUT"]), id="métodos de más"),
        pytest.param(cambiar_regla(AllowedMethods=["GET"]), id="otro método"),
        pytest.param(cambiar_regla(AllowedHeaders=["content-type"]), id="otras cabeceras"),
        pytest.param(cambiar_regla(MaxAgeSeconds=300), id="MaxAgeSeconds 300"),
        pytest.param(
            {"CORSRules": [S3_BASE["CORSRules"][0], S3_BASE["CORSRules"][0]]}, id="dos reglas"
        ),
        pytest.param({"CORSRules": []}, id="sin reglas"),
    ],
)
def test_el_cors_de_s3_rechaza_los_casos_limite(documento: dict[str, Any]) -> None:
    assert errores_cors_s3(documento, EJEMPLO)


@pytest.mark.parametrize(
    "documento",
    [
        pytest.param(cambiar_api(AllowOrigins=[PRODUCCION]), id="solo producción"),
        pytest.param(cambiar_api(AllowOrigins=["*"]), id="origen *"),
        pytest.param(cambiar_api(AllowOrigins=[*EJEMPLO, LOCAL]), id="con localhost"),
        pytest.param(cambiar_api(AllowHeaders=["authorization", "content-type"]), id="faltan"),
        pytest.param(
            cambiar_api(
                AllowHeaders=["authorization", "content-type", "idempotency-key", "if-match", "x"]
            ),
            id="cabecera de más",
        ),
        pytest.param(cambiar_api(AllowMethods=["GET", "POST", "PUT"]), id="sin DELETE"),
        pytest.param(
            cambiar_api(AllowMethods=["GET", "POST", "PUT", "DELETE", "PATCH"]), id="con PATCH"
        ),
        pytest.param(cambiar_api(ExposeHeaders=["etag"]), id="sin location"),
        pytest.param(cambiar_api(MaxAge=600), id="MaxAge 600"),
    ],
)
def test_el_cors_de_la_api_rechaza_los_casos_limite(documento: dict[str, Any]) -> None:
    assert errores_cors_api(documento, EJEMPLO)


@pytest.mark.parametrize(
    "origenes",
    [
        pytest.param([PRODUCCION, "https://abc123def.cloudfront.net/"], id="barra final"),
        pytest.param([PRODUCCION, "http://abc123def.cloudfront.net"], id="http"),
        pytest.param([PRODUCCION, "https://abc123def.example.com"], id="otro dominio"),
        pytest.param([PRODUCCION, "https://ABC123DEF.cloudfront.net"], id="mayúsculas"),
        pytest.param([PRODUCCION, PRODUCCION], id="producción repetido"),
        pytest.param([PRODUCCION, LOCAL], id="localhost"),
        pytest.param([PRODUCCION], id="falta staging"),
        pytest.param([EJEMPLO[1], PRODUCCION], id="orden cambiado"),
    ],
)
def test_los_origenes_rechazan_los_casos_limite(origenes: list[str]) -> None:
    assert errores_origenes(origenes)


# ---------------------------------------------------------------------------
# scripts/cors-desarrollo.sh con un `aws` falso
# ---------------------------------------------------------------------------
AWS_FALSO = r"""#!/usr/bin/env bash
dir="${FAKE_AWS_DIR:?}"
n="$(cat "$dir/n" 2>/dev/null || echo 0)"
n=$((n + 1))
echo "$n" >"$dir/n"
{ printf '%s\037' "$@"; printf '\n'; } >>"$dir/llamadas.log"
for arg in "$@"; do
  case "$arg" in
    file://*) cp "${arg#file://}" "$dir/copia-$n" ;;
  esac
done
case "$*" in
  *get-api*) cat "$dir/cors-actual.json" ;;
  *) echo "ok" ;;
esac
"""

CORS_ACTUAL = {
    "AllowHeaders": ["authorization", "content-type", "idempotency-key", "if-match"],
    "AllowMethods": ["GET", "POST", "PUT", "DELETE"],
    "AllowOrigins": [PRODUCCION],
    "ExposeHeaders": ["etag", "location"],
    "MaxAge": 300,
}


def preparar_entorno(tmp_path: Path) -> tuple[dict[str, str], Path]:
    bin_falso = tmp_path / "bin"
    bin_falso.mkdir()
    aws = bin_falso / "aws"
    aws.write_text(AWS_FALSO, encoding="utf-8")
    aws.chmod(0o755)
    registro = tmp_path / "registro"
    registro.mkdir()
    (registro / "cors-actual.json").write_text(json.dumps(CORS_ACTUAL), encoding="utf-8")
    entorno = {
        "PATH": f"{bin_falso}{os.pathsep}{os.environ['PATH']}",
        "HOME": str(tmp_path),
        "FAKE_AWS_DIR": str(registro),
    }
    return entorno, registro


def repositorio_con_staging_de_prueba(tmp_path: Path) -> Path:
    """Copia scripts/ e infra/ y pone en los tres JSON un origen de staging distinto del real.

    Así se comprueba que el script LEE los orígenes de infra/ y no los lleva escritos a mano.
    """
    api = cors_api()
    api["AllowOrigins"] = [PRODUCCION, STAGING_DE_PRUEBA]
    destino = tmp_path / "repo"
    shutil.copytree(RAIZ / "scripts", destino / "scripts")
    shutil.copytree(INFRA, destino / "infra")
    (destino / "infra" / "apigateway").mkdir(exist_ok=True)
    (destino / "infra" / "apigateway" / "cors.json").write_text(json.dumps(api), encoding="utf-8")
    for carpeta in BUCKETS.values():
        documento = cors_s3(carpeta)
        documento["CORSRules"][0]["AllowedOrigins"] = [PRODUCCION, STAGING_DE_PRUEBA]
        ruta = destino / "infra" / "s3" / carpeta / "cors.json"
        ruta.write_text(json.dumps(documento), encoding="utf-8")
    return destino


def ejecutar(
    repo: Path, entorno: dict[str, str], *argumentos: str
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(repo / "scripts" / "cors-desarrollo.sh"), *argumentos],
        cwd=repo,
        env=entorno,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def llamadas(registro: Path) -> list[list[str]]:
    ruta = registro / "llamadas.log"
    if not ruta.exists():
        return []
    texto = ruta.read_text(encoding="utf-8")
    return [linea.split("\x1f")[:-1] for linea in texto.split("\n") if linea]


def origenes_enviados(registro: Path) -> dict[str, list[str]]:
    """Orígenes que el script manda a la API ("api") y a cada bucket (por su nombre)."""
    enviados: dict[str, list[str]] = {}
    for posicion, argumentos in enumerate(llamadas(registro), start=1):
        if "update-api" in argumentos:
            clave = "api"
        elif "put-bucket-cors" in argumentos:
            clave = argumentos[argumentos.index("--bucket") + 1]
        else:
            continue
        copia = registro / f"copia-{posicion}"
        assert copia.exists(), f"la llamada {clave} no envía ningún archivo file://"
        datos = json.loads(copia.read_text(encoding="utf-8"))
        if clave == "api":
            enviados[clave] = datos.get("CorsConfiguration", datos)["AllowOrigins"]
        else:
            enviados[clave] = datos["CORSRules"][0]["AllowedOrigins"]
    return enviados


DESTINOS = ["api", *BUCKETS]


def test_desactivar_envia_los_origenes_del_repositorio_con_staging(tmp_path: Path) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path)

    resultado = ejecutar(repo, entorno, "desactivar")

    assert resultado.returncode == 0, resultado.stderr
    enviados = origenes_enviados(registro)
    assert sorted(enviados) == sorted(DESTINOS), f"debe cambiar la API y 2 buckets: {enviados}"
    esperado = [PRODUCCION, STAGING_DE_PRUEBA]
    for destino in DESTINOS:
        assert enviados[destino] == esperado, (
            f"{destino}: desactivar debe enviar exactamente los orígenes de infra/ {esperado}, "
            f"no {enviados[destino]}"
        )


def test_activar_anade_localhost_sin_perder_ninguno(tmp_path: Path) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path)

    resultado = ejecutar(repo, entorno, "activar")

    assert resultado.returncode == 0, resultado.stderr
    enviados = origenes_enviados(registro)
    assert sorted(enviados) == sorted(DESTINOS), f"debe cambiar la API y 2 buckets: {enviados}"
    esperado = sorted([PRODUCCION, STAGING_DE_PRUEBA, LOCAL])
    for destino in DESTINOS:
        assert sorted(enviados[destino]) == esperado, (
            f"{destino}: activar debe enviar producción, staging y {LOCAL}, no {enviados[destino]}"
        )


@pytest.mark.parametrize("argumento", [[], ["borrar"], ["ACTIVAR"]])
def test_un_argumento_invalido_da_2_y_no_llama_a_aws(tmp_path: Path, argumento: list[str]) -> None:
    entorno, registro = preparar_entorno(tmp_path)

    resultado = ejecutar(RAIZ, entorno, *argumento)

    assert resultado.returncode == 2, resultado.stderr
    assert llamadas(registro) == [], "con un argumento inválido no debe haber ninguna llamada a aws"
