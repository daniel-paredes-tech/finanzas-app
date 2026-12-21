"""El CORS de la API y de los tres buckets admite la web de producción y la de staging (ADR 0033).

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
    "finanzas-portabilidad-5b8e2c71": "portabilidad",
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
        "AllowHeaders": [
            "authorization",
            "content-type",
            "idempotency-key",
            "if-match",
            "if-none-match",
        ],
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
    "AllowHeaders": [
        "authorization",
        "content-type",
        "idempotency-key",
        "if-match",
        "if-none-match",
    ],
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
consulta=""
bucket=""
args=("$@")
for ((i = 0; i < ${#args[@]}; i++)); do
  case "${args[$i]}" in
    --query) consulta="${args[$((i + 1))]}" ;;
    --bucket) bucket="${args[$((i + 1))]}" ;;
  esac
done
# Las lecturas devuelven siempre JSON; `--query` se aplica como ruta simple (Clave.Otra[0]).
leer() { # <documento JSON>
  fallo=0
  [ -e "$dir/fallo-lectura" ] && fallo=1
  [ -n "$bucket" ] && [ -e "$dir/fallo-lectura-$bucket" ] && fallo=1
  if [ "$fallo" = 1 ]; then echo "fallo simulado de lectura" >&2; exit 255; fi
  if [ -n "$consulta" ]; then jq ".$consulta" <<<"$1"; else echo "$1"; fi
}
case "$*" in
  *get-api*) leer "$(jq '{ApiId: "z95mnpns7e", CorsConfiguration: .}' "$dir/api-real.json")" ;;
  *get-bucket-cors*) leer "$(cat "$dir/bucket-real-$bucket.json")" ;;
  *) echo "ok" ;;
esac
"""

SLEEP_FALSO = r"""#!/usr/bin/env bash
echo "$*" >>"${FAKE_AWS_DIR:?}/esperas.log"
"""

# `aws` con consistencia eventual: tras un put-bucket-cors, get-bucket-cors devuelve la
# configuración ANTERIOR tantas veces como diga el archivo `obsoleta-<bucket>` y después la nueva.
_LECTURA_NORMAL = '  *get-bucket-cors*) leer "$(cat "$dir/bucket-real-$bucket.json")" ;;\n'
_LECTURA_EVENTUAL = r"""  *put-bucket-cors*) cp "$dir/copia-$n" "$dir/put-$bucket.json"; echo ok ;;
  *get-bucket-cors*)
    origen="$dir/bucket-real-$bucket.json"
    restantes="$(cat "$dir/obsoleta-$bucket" 2>/dev/null || echo 0)"
    if [ -e "$dir/put-$bucket.json" ]; then
      if [ "$restantes" -gt 0 ]; then
        echo $((restantes - 1)) >"$dir/obsoleta-$bucket"
      else
        origen="$dir/put-$bucket.json"
      fi
    fi
    leer "$(cat "$origen")" ;;
"""
assert _LECTURA_NORMAL in AWS_FALSO
AWS_CONSISTENCIA = AWS_FALSO.replace(_LECTURA_NORMAL, _LECTURA_EVENTUAL)

# `jq` que falla con un código dado en la N-ésima llamada con `-e` (la comparación con infra/)
# y en lo demás delega en el jq real.
JQ_FALSO = r"""#!/usr/bin/env bash
dir="${FAKE_AWS_DIR:?}"
for arg in "$@"; do
  case "$arg" in
    -e | -ne | -en | --exit-status)
      n="$(cat "$dir/jq-e" 2>/dev/null || echo 0)"
      n=$((n + 1))
      echo "$n" >"$dir/jq-e"
      if [ "$n" = "${FAKE_JQ_EN:?}" ]; then exit "${FAKE_JQ_CODIGO:?}"; fi
      break ;;
  esac
done
exec "${JQ_REAL:?}" "$@"
"""

ESCRITURAS = ("update-api", "put-bucket-cors", "delete-bucket-cors")


def con_consistencia_eventual(entorno: dict[str, str], registro: Path, obsoletas: int) -> None:
    """Cada bucket devuelve `obsoletas` veces la configuración anterior tras escribirse."""
    aws = Path(entorno["PATH"].split(os.pathsep)[0]) / "aws"
    aws.write_text(AWS_CONSISTENCIA, encoding="utf-8")
    for bucket in BUCKETS:
        (registro / f"obsoleta-{bucket}").write_text(str(obsoletas), encoding="utf-8")


def con_jq_que_falla(entorno: dict[str, str], codigo: int, en_la_comparacion: int) -> None:
    """La comparación número N (1 = API, 2 a 4 = buckets) sale de jq con ese código."""
    jq_real = shutil.which("jq")
    if jq_real is None:
        pytest.skip("hace falta jq para ejecutar el script")
    jq = Path(entorno["PATH"].split(os.pathsep)[0]) / "jq"
    jq.write_text(JQ_FALSO, encoding="utf-8")
    jq.chmod(0o755)
    entorno["JQ_REAL"] = jq_real
    entorno["FAKE_JQ_CODIGO"] = str(codigo)
    entorno["FAKE_JQ_EN"] = str(en_la_comparacion)


def con_origenes_api(documento: dict[str, Any], origenes: list[str]) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    copia["AllowOrigins"] = list(origenes)
    return copia


def con_origenes_s3(documento: dict[str, Any], origenes: list[str]) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    copia["CORSRules"][0]["AllowedOrigins"] = list(origenes)
    return copia


def preparar_entorno(
    tmp_path: Path,
    repo: Path | None = None,
    origenes: list[str] | None = None,
    api_real: dict[str, Any] | None = None,
    buckets_reales: dict[str, dict[str, Any]] | None = None,
    fallo_de_lectura: bool = False,
    fallo_de_lectura_del_bucket: str | None = None,
) -> tuple[dict[str, str], Path]:
    """Un `aws` falso cuyo estado real es el de infra/ del repo con esos orígenes.

    Por defecto el estado real solo tiene la web de producción (lo que había antes de staging).
    `api_real` y `buckets_reales` (por carpeta) sustituyen el estado entero de esa pieza.
    `fallo_de_lectura_del_bucket` hace fallar solo la lectura de ese bucket (por su nombre).
    Un `sleep` falso registra las esperas y vuelve al instante: ningún test espera de verdad.
    """
    infra = (repo or RAIZ) / "infra"
    reales = [PRODUCCION] if origenes is None else origenes
    bin_falso = tmp_path / "bin"
    bin_falso.mkdir()
    aws = bin_falso / "aws"
    aws.write_text(AWS_FALSO, encoding="utf-8")
    aws.chmod(0o755)
    espera = bin_falso / "sleep"
    espera.write_text(SLEEP_FALSO, encoding="utf-8")
    espera.chmod(0o755)
    registro = tmp_path / "registro"
    registro.mkdir()
    api = api_real or con_origenes_api(leer_json(infra / "apigateway" / "cors.json"), reales)
    (registro / "api-real.json").write_text(json.dumps(api), encoding="utf-8")
    for bucket, carpeta in BUCKETS.items():
        documento = (buckets_reales or {}).get(carpeta) or con_origenes_s3(
            leer_json(infra / "s3" / carpeta / "cors.json"), reales
        )
        (registro / f"bucket-real-{bucket}.json").write_text(
            json.dumps(documento), encoding="utf-8"
        )
    if fallo_de_lectura:
        (registro / "fallo-lectura").write_text("1", encoding="utf-8")
    if fallo_de_lectura_del_bucket:
        marca = registro / f"fallo-lectura-{fallo_de_lectura_del_bucket}"
        marca.write_text("1", encoding="utf-8")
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


def configuracion_enviada(registro: Path) -> dict[str, dict[str, Any]]:
    """Configuración COMPLETA que el script manda a la API ("api") y a cada bucket (por nombre)."""
    enviadas: dict[str, dict[str, Any]] = {}
    for posicion, argumentos in enumerate(llamadas(registro), start=1):
        if "update-api" in argumentos:
            clave = "api"
        elif "put-bucket-cors" in argumentos:
            clave = argumentos[argumentos.index("--bucket") + 1]
        else:
            continue
        datos = json.loads((registro / f"copia-{posicion}").read_text(encoding="utf-8"))
        enviadas[clave] = datos["CorsConfiguration"] if clave == "api" else datos
    return enviadas


def sin_origenes_api(documento: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in documento.items() if k != "AllowOrigins"}


def sin_origenes_s3(documento: dict[str, Any]) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    for regla in copia["CORSRules"]:
        regla.pop("AllowedOrigins", None)
    return copia


def escrituras(registro: Path) -> list[list[str]]:
    return [a for a in llamadas(registro) if any(escritura in a for escritura in ESCRITURAS)]


def lecturas_antes_de_escribir(registro: Path) -> bool:
    """Lee la API y los tres buckets antes de la primera escritura."""
    vistas: set[str] = set()
    for argumentos in llamadas(registro):
        if any(escritura in argumentos for escritura in ESCRITURAS):
            break
        if "get-api" in argumentos:
            vistas.add("api")
        elif "get-bucket-cors" in argumentos:
            vistas.add(argumentos[argumentos.index("--bucket") + 1])
    return vistas == {"api", *BUCKETS}


DESTINOS = ["api", *BUCKETS]


def test_desactivar_envia_los_origenes_del_repositorio_con_staging(tmp_path: Path) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path)

    resultado = ejecutar(repo, entorno, "desactivar")

    assert resultado.returncode == 0, resultado.stderr
    enviados = origenes_enviados(registro)
    assert sorted(enviados) == sorted(DESTINOS), f"debe cambiar la API y 3 buckets: {enviados}"
    esperado = [PRODUCCION, STAGING_DE_PRUEBA]
    for destino in DESTINOS:
        assert enviados[destino] == esperado, (
            f"{destino}: desactivar debe enviar exactamente los orígenes de infra/ {esperado}, "
            f"no {enviados[destino]}"
        )
    completas = configuracion_enviada(registro)
    assert completas["api"] == leer_json(repo / "infra" / "apigateway" / "cors.json"), (
        "la API debe recibir la configuración completa de infra/apigateway/cors.json"
    )
    for bucket, carpeta in BUCKETS.items():
        assert completas[bucket] == leer_json(repo / "infra" / "s3" / carpeta / "cors.json"), (
            f"{bucket} debe recibir la configuración completa de infra/s3/{carpeta}/cors.json"
        )


def test_activar_anade_localhost_sin_perder_ninguno(tmp_path: Path) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path)

    resultado = ejecutar(repo, entorno, "activar")

    assert resultado.returncode == 0, resultado.stderr
    enviados = origenes_enviados(registro)
    assert sorted(enviados) == sorted(DESTINOS), f"debe cambiar la API y 3 buckets: {enviados}"
    esperado = sorted([PRODUCCION, STAGING_DE_PRUEBA, LOCAL])
    for destino in DESTINOS:
        assert sorted(enviados[destino]) == esperado, (
            f"{destino}: activar debe enviar producción, staging y {LOCAL}, no {enviados[destino]}"
        )
    completas = configuracion_enviada(registro)
    api = leer_json(repo / "infra" / "apigateway" / "cors.json")
    assert sin_origenes_api(completas["api"]) == sin_origenes_api(api), (
        "al activar, la API debe conservar todo lo demás de infra/apigateway/cors.json"
    )
    for bucket, carpeta in BUCKETS.items():
        documento = leer_json(repo / "infra" / "s3" / carpeta / "cors.json")
        assert sin_origenes_s3(completas[bucket]) == sin_origenes_s3(documento), (
            f"al activar, {bucket} debe conservar todo lo demás de infra/s3/{carpeta}/cors.json"
        )


@pytest.mark.parametrize("argumento", [[], ["borrar"], ["ACTIVAR"]])
def test_un_argumento_invalido_da_2_y_no_llama_a_aws(tmp_path: Path, argumento: list[str]) -> None:
    entorno, registro = preparar_entorno(tmp_path)

    resultado = ejecutar(RAIZ, entorno, *argumento)

    assert resultado.returncode == 2, resultado.stderr
    assert llamadas(registro) == [], "con un argumento inválido no debe haber ninguna llamada a aws"


# ---------------------------------------------------------------------------
# El script lee el estado real y aborta, sin escribir, si difiere en algo más que los orígenes
# ---------------------------------------------------------------------------
ACCIONES = ["activar", "desactivar"]


def mutar_api_real(repo: Path, **cambios: Any) -> dict[str, Any]:
    """El CORS real de la API: el de infra/ con otros orígenes y estos cambios."""
    real = con_origenes_api(leer_json(repo / "infra" / "apigateway" / "cors.json"), [PRODUCCION])
    real.update(cambios)
    return real


def mutar_bucket_real(repo: Path, carpeta: str, **cambios: Any) -> dict[str, Any]:
    real = con_origenes_s3(leer_json(repo / "infra" / "s3" / carpeta / "cors.json"), [PRODUCCION])
    real["CORSRules"][0].update(cambios)
    return real


def estado_real_extra(repo: Path, nombre: str) -> dict[str, Any]:
    """Los casos en los que lo real difiere de infra/ en algo que no son los orígenes."""
    api = leer_json(repo / "infra" / "apigateway" / "cors.json")
    mutaciones: dict[str, dict[str, Any]] = {
        "api: una cabecera permitida más": {
            "api_real": mutar_api_real(repo, AllowHeaders=[*api["AllowHeaders"], "x-extra"])
        },
        "api: falta una cabecera permitida": {
            "api_real": mutar_api_real(repo, AllowHeaders=api["AllowHeaders"][:-1])
        },
        "api: un método más": {
            "api_real": mutar_api_real(repo, AllowMethods=[*api["AllowMethods"], "PATCH"])
        },
        "api: otra ExposeHeaders": {"api_real": mutar_api_real(repo, ExposeHeaders=["etag"])},
        "api: otro MaxAge": {"api_real": mutar_api_real(repo, MaxAge=600)},
        "api: una clave más": {"api_real": mutar_api_real(repo, AllowCredentials=True)},
    }
    for carpeta in BUCKETS.values():
        mutaciones[f"{carpeta}: otro MaxAgeSeconds"] = {
            "buckets_reales": {carpeta: mutar_bucket_real(repo, carpeta, MaxAgeSeconds=600)}
        }
        mutaciones[f"{carpeta}: otros AllowedHeaders"] = {
            "buckets_reales": {carpeta: mutar_bucket_real(repo, carpeta, AllowedHeaders=["x"])}
        }
        mutaciones[f"{carpeta}: un método más"] = {
            "buckets_reales": {
                carpeta: mutar_bucket_real(repo, carpeta, AllowedMethods=["POST", "PUT"])
            }
        }
        mutaciones[f"{carpeta}: ExposeHeaders"] = {
            "buckets_reales": {carpeta: mutar_bucket_real(repo, carpeta, ExposeHeaders=["etag"])}
        }
        doble = mutar_bucket_real(repo, carpeta)
        doble["CORSRules"].append(copy.deepcopy(doble["CORSRules"][0]))
        mutaciones[f"{carpeta}: una segunda regla"] = {"buckets_reales": {carpeta: doble}}
    return mutaciones[nombre]


def nombres_de_diferencias() -> list[str]:
    nombres = [
        "api: una cabecera permitida más",
        "api: falta una cabecera permitida",
        "api: un método más",
        "api: otra ExposeHeaders",
        "api: otro MaxAge",
        "api: una clave más",
    ]
    for carpeta in BUCKETS.values():
        nombres += [
            f"{carpeta}: otro MaxAgeSeconds",
            f"{carpeta}: otros AllowedHeaders",
            f"{carpeta}: un método más",
            f"{carpeta}: ExposeHeaders",
            f"{carpeta}: una segunda regla",
        ]
    return nombres


@pytest.mark.parametrize("accion", ACCIONES)
@pytest.mark.parametrize("diferencia", nombres_de_diferencias())
def test_si_lo_real_difiere_en_algo_que_no_son_los_origenes_aborta_sin_escribir(
    tmp_path: Path, accion: str, diferencia: str
) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo, **estado_real_extra(repo, diferencia))

    resultado = ejecutar(repo, entorno, accion)

    assert resultado.returncode != 0, f"{diferencia}: debe abortar\n{resultado.stdout}"
    assert resultado.stderr.strip(), f"{diferencia}: debe explicar por qué aborta (stderr vacío)"
    escritas = escrituras(registro)
    assert escritas == [], f"{diferencia}: no debe escribir nada: {escritas}"
    leidas = [a for a in llamadas(registro) if "get-api" in a or "get-bucket-cors" in a]
    assert leidas, "debe haber leído el estado real antes de decidir"


@pytest.mark.parametrize("accion", ACCIONES)
def test_si_no_puede_leer_el_estado_real_aborta_sin_escribir(tmp_path: Path, accion: str) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo, fallo_de_lectura=True)

    resultado = ejecutar(repo, entorno, accion)

    assert resultado.returncode != 0, "sin poder leer lo real no debe escribir"
    assert escrituras(registro) == []


@pytest.mark.parametrize("accion", ACCIONES)
def test_con_lo_real_igual_a_infra_lee_todo_antes_de_escribir_y_escribe(
    tmp_path: Path, accion: str
) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo, origenes=[PRODUCCION, STAGING_DE_PRUEBA])

    resultado = ejecutar(repo, entorno, accion)

    assert resultado.returncode == 0, resultado.stderr
    assert sorted(configuracion_enviada(registro)) == sorted(DESTINOS), "debe escribir los cuatro"
    assert lecturas_antes_de_escribir(registro), (
        "debe leer la API y los tres buckets ANTES de la primera escritura (todo o nada)"
    )


@pytest.mark.parametrize("accion", ACCIONES)
@pytest.mark.parametrize(
    "origenes",
    [
        pytest.param([PRODUCCION], id="solo producción (antes de staging)"),
        pytest.param([PRODUCCION, LOCAL], id="con localhost"),
        pytest.param([PRODUCCION, STAGING_DE_PRUEBA, LOCAL], id="con staging y localhost"),
        pytest.param([PRODUCCION, "https://otro0000000.cloudfront.net"], id="otro staging"),
    ],
)
def test_si_lo_real_solo_difiere_en_los_origenes_escribe(
    tmp_path: Path, accion: str, origenes: list[str]
) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo, origenes=origenes)

    resultado = ejecutar(repo, entorno, accion)

    assert resultado.returncode == 0, resultado.stderr
    assert sorted(configuracion_enviada(registro)) == sorted(DESTINOS), "debe escribir los cuatro"
    assert lecturas_antes_de_escribir(registro)


def test_el_orden_de_las_listas_reales_no_cuenta_como_diferencia(tmp_path: Path) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    api = leer_json(repo / "infra" / "apigateway" / "cors.json")
    real = mutar_api_real(
        repo,
        AllowHeaders=list(reversed(api["AllowHeaders"])),
        AllowMethods=list(reversed(api["AllowMethods"])),
    )
    entorno, registro = preparar_entorno(tmp_path, repo, api_real=real)

    resultado = ejecutar(repo, entorno, "desactivar")

    assert resultado.returncode == 0, resultado.stderr
    assert "api" in configuracion_enviada(registro)


# ---------------------------------------------------------------------------
# Un bucket que no se puede leer: no se escribe en ningún sitio (ni API ni buckets)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("accion", ACCIONES)
@pytest.mark.parametrize("bucket", sorted(BUCKETS))
def test_si_falla_la_lectura_de_un_bucket_aborta_sin_escribir_en_ningun_sitio(
    tmp_path: Path, accion: str, bucket: str
) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo, fallo_de_lectura_del_bucket=bucket)

    resultado = ejecutar(repo, entorno, accion)

    assert resultado.returncode != 0, "sin poder leer un bucket no debe escribir"
    assert bucket in resultado.stderr, f"debe decir qué bucket falla: {resultado.stderr}"
    assert escrituras(registro) == [], "no debe escribir ni en la API ni en ningún bucket"
    assert any("get-api" in a for a in llamadas(registro)), "la API sí se lee antes de decidir"


# ---------------------------------------------------------------------------
# Relectura tras put-bucket-cors: informativa, con reintentos por consistencia eventual
# ---------------------------------------------------------------------------
def relecturas_tras_escribir(registro: Path, bucket: str) -> int:
    """Lecturas de ese bucket (get-bucket-cors) posteriores a su put-bucket-cors."""
    escrito = False
    cuantas = 0
    for argumentos in llamadas(registro):
        if "--bucket" not in argumentos or argumentos[argumentos.index("--bucket") + 1] != bucket:
            continue
        if "put-bucket-cors" in argumentos:
            escrito = True
        elif escrito and "get-bucket-cors" in argumentos:
            cuantas += 1
    return cuantas


def esperas(registro: Path) -> list[str]:
    ruta = registro / "esperas.log"
    return ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []


def marca_de_lo_nuevo(accion: str) -> str:
    """Origen que solo aparece en la relectura si ya se ve lo recién escrito."""
    return LOCAL if accion == "activar" else STAGING_DE_PRUEBA


@pytest.mark.parametrize("accion", ACCIONES)
def test_la_relectura_reintenta_hasta_ver_los_origenes_nuevos(tmp_path: Path, accion: str) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo)
    con_consistencia_eventual(entorno, registro, obsoletas=2)

    resultado = ejecutar(repo, entorno, accion)

    assert resultado.returncode == 0, resultado.stderr
    for bucket in BUCKETS:
        assert relecturas_tras_escribir(registro, bucket) == 3, (
            f"{bucket}: 2 lecturas con la configuración anterior y una buena = 3 intentos"
        )
    assert resultado.stdout.count(marca_de_lo_nuevo(accion)) >= len(BUCKETS), (
        "la salida debe mostrar, por cada bucket, los orígenes nuevos ya leídos"
    )
    assert len(esperas(registro)) >= 2 * len(BUCKETS), "debe esperar (sleep) entre intentos"
    assert resultado.stderr.strip() == "", "si al final coinciden no hay nada que avisar"
    assert len(escrituras(registro)) == 4, "reintentar es solo leer: una escritura por pieza"


@pytest.mark.parametrize("accion", ACCIONES)
def test_si_la_relectura_coincide_a_la_primera_no_espera_ni_repite(
    tmp_path: Path, accion: str
) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo)
    con_consistencia_eventual(entorno, registro, obsoletas=0)

    resultado = ejecutar(repo, entorno, accion)

    assert resultado.returncode == 0, resultado.stderr
    for bucket in BUCKETS:
        assert relecturas_tras_escribir(registro, bucket) == 1
    assert esperas(registro) == []
    assert resultado.stderr.strip() == ""


@pytest.mark.parametrize("accion", ACCIONES)
def test_si_la_relectura_nunca_coincide_avisa_sin_fallar_y_con_intentos_acotados(
    tmp_path: Path, accion: str
) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo)
    con_consistencia_eventual(entorno, registro, obsoletas=1000)

    resultado = ejecutar(repo, entorno, accion)

    # La relectura es informativa: la escritura ya se hizo bien, el script no falla por ella.
    assert resultado.returncode == 0, resultado.stderr
    assert len(escrituras(registro)) == 4, "las cuatro escrituras se han hecho"
    for bucket in BUCKETS:
        intentos = relecturas_tras_escribir(registro, bucket)
        assert 3 <= intentos <= 10, f"{bucket}: unos pocos intentos (3 a 10), no {intentos}"
        assert bucket in resultado.stderr, f"debe avisar en stderr de {bucket}: {resultado.stderr}"
    assert esperas(registro), "los reintentos esperan entre intentos"


# ---------------------------------------------------------------------------
# Un error de jq no es "difiere de infra/"
# ---------------------------------------------------------------------------
NO_SE_PUDO_COMPARAR = re.compile(r"no (he podido|se pudo|pude) comparar", re.IGNORECASE)
COMPARACIONES = {1: "la API", 2: "importaciones", 3: "tickets", 4: "portabilidad"}


@pytest.mark.parametrize("accion", ACCIONES)
@pytest.mark.parametrize("codigo", [2, 3, 5])
@pytest.mark.parametrize("comparacion", sorted(COMPARACIONES))
def test_un_error_de_jq_se_dice_como_error_y_no_como_diferencia(
    tmp_path: Path, accion: str, codigo: int, comparacion: int
) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo, origenes=[PRODUCCION, STAGING_DE_PRUEBA])
    con_jq_que_falla(entorno, codigo, comparacion)

    resultado = ejecutar(repo, entorno, accion)

    assert resultado.returncode != 0, "con un error de jq no debe seguir"
    assert escrituras(registro) == [], "con un error de jq no debe escribir nada"
    mensaje = resultado.stderr
    assert NO_SE_PUDO_COMPARAR.search(mensaje), f"debe decir que no pudo comparar: {mensaje}"
    assert "jq" in mensaje.lower(), f"debe nombrar el error de jq: {mensaje}"
    assert "difiere" not in mensaje.lower(), f"un error no es una diferencia: {mensaje}"


@pytest.mark.parametrize("accion", ACCIONES)
@pytest.mark.parametrize("comparacion", sorted(COMPARACIONES))
def test_jq_con_codigo_1_si_es_una_diferencia_y_lo_dice(
    tmp_path: Path, accion: str, comparacion: int
) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo, origenes=[PRODUCCION, STAGING_DE_PRUEBA])
    con_jq_que_falla(entorno, 1, comparacion)

    resultado = ejecutar(repo, entorno, accion)

    assert (registro / "jq-e").exists(), "la comparación debe hacerse con jq -e"
    assert resultado.returncode != 0
    assert escrituras(registro) == []
    assert "difiere" in resultado.stderr.lower(), resultado.stderr
    assert not NO_SE_PUDO_COMPARAR.search(resultado.stderr), resultado.stderr


@pytest.mark.parametrize("accion", ACCIONES)
@pytest.mark.parametrize(
    "pieza", ["apigateway", "s3/importaciones", "s3/tickets", "s3/portabilidad"]
)
def test_un_json_de_infra_roto_es_un_error_de_comparacion_no_una_diferencia(
    tmp_path: Path, accion: str, pieza: str
) -> None:
    repo = repositorio_con_staging_de_prueba(tmp_path)
    entorno, registro = preparar_entorno(tmp_path, repo, origenes=[PRODUCCION, STAGING_DE_PRUEBA])
    # Se rompe después de preparar el `aws` falso, que necesita el JSON válido para construirse.
    (repo / "infra" / pieza / "cors.json").write_text("{ esto no es json", encoding="utf-8")

    resultado = ejecutar(repo, entorno, accion)

    assert resultado.returncode != 0
    assert escrituras(registro) == [], "con un JSON roto no debe escribir nada"
    assert NO_SE_PUDO_COMPARAR.search(resultado.stderr), resultado.stderr
    assert "difiere" not in resultado.stderr.lower(), resultado.stderr
