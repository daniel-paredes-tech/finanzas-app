"""`scripts/deploy-frontend.sh` recibe el destino por variables de entorno (mejora 02, plan 3.5).

El script se ejecuta de verdad con `bash`, en un entorno limpio, con un `aws` y un `npm` falsos
delante en el PATH que registran sus argumentos. El script se copia a una carpeta temporal para
que el build falso deje su `dist/` allí y no en el repositorio. Ningún test llama a AWS ni a la red.
"""

import os
import re
import shutil
import subprocess
from fnmatch import fnmatch
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[3]

BUCKET = "finanzas-web-staging-1a2b3c4d"
DISTRIBUCION = "E1A2B3C4D5E6F7"
BUCKET_PRODUCCION = "finanzas-web-79d2d087"
URL_API = "https://abc123def4.execute-api.eu-south-2.amazonaws.com"
POOL = "eu-south-2_AbCdEf123"
CLIENTE = "abcdefghij0123456789klmnop"
SUELTO = "ejemplo-importacion.csv"  # archivo de la raíz de dist/ (viene de frontend/public/)
OTRO_SUELTO = "favicon.svg"

AWS_FALSO = r"""#!/usr/bin/env bash
dir="${FAKE_DIR:?}"
{ printf '%s\037' "$@"; printf '\n'; } >>"$dir/aws.log"
json=0
palabras=()
i=1
while [ "$i" -le "$#" ]; do
  arg="${!i}"
  case "$arg" in
    json) json=1; palabras+=("$arg") ;;
    --profile | --region | --output | --query) i=$((i + 1)) ;;
    --*) ;;
    *) palabras+=("$arg") ;;
  esac
  i=$((i + 1))
done
for arg in "$@"; do [ "$arg" = json ] && json=1; done
case "${palabras[0]-} ${palabras[1]-}" in
  "s3api list-buckets")
    if [ "$json" = 1 ]; then
      printf '['
      sep=''
      for b in $FAKE_BUCKETS; do printf '%s"%s"' "$sep" "$b"; sep=','; done
      printf ']\n'
    else
      echo "$FAKE_BUCKETS" | tr ' ' '\t'
    fi ;;
  "cloudfront list-distributions") echo "EFAKEDIST00001" ;;
  "cloudfront get-distribution") echo "dfake0000.cloudfront.net" ;;
  "cloudfront create-invalidation") echo "IFAKEINV0001" ;;
  "apigatewayv2 get-apis") echo "https://abc123def4.execute-api.eu-south-2.amazonaws.com" ;;
  "cognito-idp list-user-pools") echo "eu-south-2_AbCdEf123" ;;
  "cognito-idp list-user-pool-clients") echo "abcdefghij0123456789klmnop" ;;
  *) : ;;
esac
"""

NPM_FALSO = r"""#!/usr/bin/env bash
dir="${FAKE_DIR:?}"
{ printf '%s\037' "$@"; printf '\n'; } >>"$dir/npm.log"
{
  echo "VITE_API_URL=${VITE_API_URL-<sin definir>}"
  echo "VITE_COGNITO_USER_POOL_ID=${VITE_COGNITO_USER_POOL_ID-<sin definir>}"
  echo "VITE_COGNITO_CLIENTE_ID=${VITE_COGNITO_CLIENTE_ID-<sin definir>}"
  echo "VITE_ENTORNO=${VITE_ENTORNO-<sin definir>}"
} >>"$dir/npm-env.log"
mkdir -p dist/assets
# FAKE_INDEX: un build que ignora la variable y deja el HTML que se le diga (para la guarda tras
# construir, plan 5.2.4). Sin ella, un index.html sin marca.
echo "${FAKE_INDEX:-<html></html>}" >dist/index.html
echo 'console.log(1)' >dist/assets/x.js
echo 'fecha,importe,concepto' >dist/ejemplo-importacion.csv
# FAKE_INDEX_MODO: deja el index.html con esos permisos (000: existe pero no se puede leer).
if [ -n "${FAKE_INDEX_MODO-}" ]; then chmod "$FAKE_INDEX_MODO" dist/index.html; fi
"""

CONFIG_CENTINELA = """#!/usr/bin/env bash
touch "${FAKE_DIR:?}/config-ejecutado"
echo "export VITE_API_URL=x"
"""


def escribir_ejecutable(ruta: Path, contenido: str) -> None:
    ruta.write_text(contenido, encoding="utf-8")
    ruta.chmod(0o755)


def orden(argumentos: list[str]) -> tuple[str, str]:
    """Servicio y comando de una llamada a aws, sin contar `--profile <perfil>`."""
    palabras: list[str] = []
    saltar = False
    for argumento in argumentos:
        if saltar:
            saltar = False
        elif argumento == "--profile":
            saltar = True
        elif not argumento.startswith("--"):
            palabras.append(argumento)
        if len(palabras) == 2:
            break
    return (palabras[0], palabras[1]) if len(palabras) == 2 else ("", "")


def valor_de(argumentos: list[str], opcion: str) -> str | None:
    if opcion not in argumentos:
        return None
    return argumentos[argumentos.index(opcion) + 1]


def valores_tras(argumentos: list[str], opcion: str) -> list[str]:
    """Los valores que siguen a una opción, hasta la siguiente opción."""
    if opcion not in argumentos:
        return []
    resto = argumentos[argumentos.index(opcion) + 1 :]
    valores = []
    for valor in resto:
        if valor.startswith("--"):
            break
        valores.append(valor)
    return valores


class Entorno:
    """Un repositorio falso (solo scripts/), un PATH con aws y npm falsos y su registro."""

    def __init__(self, tmp_path: Path, buckets: str, config_centinela: bool = False) -> None:
        self.tmp = tmp_path
        self.repo = tmp_path / "repo"
        shutil.copytree(RAIZ / "scripts", self.repo / "scripts")
        (self.repo / "frontend").mkdir()
        if config_centinela:
            escribir_ejecutable(self.repo / "scripts" / "config-frontend.sh", CONFIG_CENTINELA)
        bin_falso = tmp_path / "bin"
        bin_falso.mkdir()
        escribir_ejecutable(bin_falso / "aws", AWS_FALSO)
        escribir_ejecutable(bin_falso / "npm", NPM_FALSO)
        self.registro = tmp_path / "registro"
        self.registro.mkdir()
        self.base = {
            "PATH": f"{bin_falso}{os.pathsep}{os.environ['PATH']}",
            "HOME": str(tmp_path),
            "FAKE_DIR": str(self.registro),
            "FAKE_BUCKETS": buckets,
        }

    def dist_completo(
        self,
        sueltos: tuple[str, ...] = (SUELTO,),
        index: str = "<html></html>",
        js: str = "console.log(1)",
    ) -> Path:
        dist = self.tmp / "dist-listo"
        (dist / "assets").mkdir(parents=True)
        (dist / "index.html").write_text(index, encoding="utf-8")
        (dist / "assets" / "x.js").write_text(js, encoding="utf-8")
        for nombre in sueltos:
            (dist / nombre).write_text("contenido", encoding="utf-8")
        return dist.resolve()

    def ejecutar(self, variables: dict[str, str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(self.repo / "scripts" / "deploy-frontend.sh")],
            cwd=self.repo,
            env={**self.base, **variables},
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )

    def _leer(self, nombre: str) -> list[list[str]]:
        ruta = self.registro / nombre
        if not ruta.exists():
            return []
        texto = ruta.read_text(encoding="utf-8")
        return [linea.split("\x1f")[:-1] for linea in texto.split("\n") if linea]

    def aws(self) -> list[list[str]]:
        return self._leer("aws.log")

    def npm(self) -> list[list[str]]:
        return self._leer("npm.log")

    def entorno_de_npm(self) -> list[str]:
        ruta = self.registro / "npm-env.log"
        return ruta.read_text(encoding="utf-8").splitlines() if ruta.exists() else []


DOS_BUCKETS = f"{BUCKET_PRODUCCION} finanzas-web-staging-1a2b3c4d"


def resumen(resultado: subprocess.CompletedProcess[str], entorno: Entorno) -> str:
    return (
        f"salida: {resultado.stdout[-300:]}\nerror: {resultado.stderr[-300:]}\n"
        f"llamadas a aws: {entorno.aws()}"
    )


def subidas_o_invalidaciones(llamadas: list[list[str]]) -> list[list[str]]:
    invalidar = ("cloudfront", "create-invalidation")
    return [a for a in llamadas if orden(a)[0] == "s3" or orden(a) == invalidar]


ETAPAS = ["assets", "sueltos", "index", "borrar", "invalidar"]
CI = {"GITHUB_ACTIONS": "true", "AWS_PERFIL": ""}  # el CD: credenciales del entorno, sin perfil


def etapa(llamada: list[str], dist: Path) -> str:
    """Qué paso del despliegue es una llamada a aws (el origen es el 3.er argumento)."""
    comando = orden(llamada)
    if comando == ("cloudfront", "create-invalidation"):
        return "invalidar"
    if comando[0] != "s3":
        return "consulta"
    origen = Path(llamada[2]).resolve()
    if comando[1] == "cp" and origen == dist / "index.html":
        return "index"
    if comando[1] == "sync" and origen == dist / "assets":
        return "borrar" if "--delete" in llamada else "assets"
    if origen == dist or (comando[1] == "cp" and origen.parent == dist):
        return "sueltos"
    return "ajena"


def secuencia(llamadas: list[list[str]], dist: Path) -> list[str]:
    """Los pasos del despliegue en orden, juntando los consecutivos del mismo tipo."""
    pasos = [etapa(a, dist) for a in llamadas]
    pasos = [paso for paso in pasos if paso != "consulta"]
    return [paso for i, paso in enumerate(pasos) if i == 0 or paso != pasos[i - 1]]


def unica(llamadas: list[list[str]], dist: Path, nombre: str) -> list[str]:
    elegidas = [a for a in llamadas if etapa(a, dist) == nombre]
    assert len(elegidas) == 1, f"debe haber una sola llamada de tipo {nombre}: {elegidas}"
    return elegidas[0]


def excluye(llamada: list[str], ruta: str) -> bool:
    return any(fnmatch(ruta, patron) for patron in valores_de(llamada, "--exclude"))


def valores_de(argumentos: list[str], opcion: str) -> list[str]:
    """Todos los valores de una opción repetida (`--exclude a --exclude b`)."""
    return [argumentos[i + 1] for i, a in enumerate(argumentos) if a == opcion]


def archivos_sueltos_subidos(
    llamadas: list[list[str]], dist: Path, bucket: str = BUCKET
) -> dict[str, list[str]]:
    """Archivo de la raíz de dist/ (salvo index.html) -> la llamada que lo sube.

    Vale tanto un `s3 cp` por archivo como un `s3 sync` de la raíz (con --exclude de index.html
    y de assets/, que tienen su propio paso).
    """
    subidos: dict[str, list[str]] = {}
    for llamada in llamadas:
        if etapa(llamada, dist) != "sueltos":
            continue
        if orden(llamada)[1] == "cp":
            nombre = Path(llamada[2]).name
            assert llamada[3] == f"s3://{bucket}/{nombre}", f"destino inesperado: {llamada}"
            subidos[nombre] = llamada
            continue
        assert llamada[3] in (f"s3://{bucket}", f"s3://{bucket}/"), f"destino raro: {llamada}"
        assert excluye(llamada, "index.html"), f"el sync de la raíz excluye index.html: {llamada}"
        assert excluye(llamada, "assets/x.js"), f"el sync de la raíz excluye assets/: {llamada}"
        for archivo in dist.iterdir():
            if not archivo.is_file() or archivo.name == "index.html":
                continue
            if not excluye(llamada, archivo.name):
                subidos[archivo.name] = llamada
    return subidos


# ---------------------------------------------------------------------------
# 1. Con destino y carpeta ya construida: solo sube e invalida
# ---------------------------------------------------------------------------
def test_con_destino_y_dist_solo_sube_e_invalida_en_orden(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    dist = entorno.dist_completo()
    variables = {
        "WEB_BUCKET": BUCKET,
        "WEB_DISTRIBUCION": DISTRIBUCION,
        "WEB_DIST": str(dist),
        **CI,
    }

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 0, resumen(resultado, entorno)
    llamadas = entorno.aws()
    permitidas = {
        ("s3", "sync"),
        ("s3", "cp"),
        ("cloudfront", "create-invalidation"),
        ("cloudfront", "get-distribution"),
    }
    ajenas = [orden(a) for a in llamadas if orden(a) not in permitidas]
    assert not ajenas, f"con destino explícito no debe llamar a: {ajenas}"
    con_perfil = [a for a in llamadas if "--profile" in a]
    assert not con_perfil, f"con AWS_PERFIL vacío ninguna llamada lleva --profile: {con_perfil}"
    assert entorno.npm() == [], "con WEB_DIST no debe ejecutar npm (no construye)"

    assert secuencia(llamadas, dist) == ETAPAS, (
        "orden esperado: assets, archivos sueltos, index.html, borrar assets viejos, invalidación"
        f"\nllamadas: {[orden(a) for a in llamadas]}"
    )
    assets = unica(llamadas, dist, "assets")
    index = unica(llamadas, dist, "index")
    borrar = unica(llamadas, dist, "borrar")
    invalidar = unica(llamadas, dist, "invalidar")
    assert f"s3://{BUCKET}/assets" in assets
    assert "immutable" in (valor_de(assets, "--cache-control") or "")
    assert "--delete" not in assets, "el primer sync no debe borrar"
    assert Path(assets[2]).resolve() == dist / "assets"
    assert f"s3://{BUCKET}/index.html" in index
    assert valor_de(index, "--cache-control") == "no-cache"
    assert Path(index[2]).resolve() == dist / "index.html"
    assert "--delete" in borrar, "el sync de assets viejos debe llevar --delete"
    assert f"s3://{BUCKET}/assets" in borrar
    assert valor_de(invalidar, "--distribution-id") == DISTRIBUCION
    assert valores_tras(invalidar, "--paths") == ["/", "/index.html"]


# ---------------------------------------------------------------------------
# 2. Las dos o ninguna
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("con_dist", [True, False], ids=["con WEB_DIST", "sin WEB_DIST"])
@pytest.mark.parametrize(
    "variable",
    [{"WEB_BUCKET": BUCKET}, {"WEB_DISTRIBUCION": DISTRIBUCION}],
    ids=["solo WEB_BUCKET", "solo WEB_DISTRIBUCION"],
)
def test_solo_una_de_las_dos_variables_falla_sin_llamar_a_aws(
    tmp_path: Path, variable: dict[str, str], con_dist: bool
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = dict(variable)
    if con_dist:
        variables["WEB_DIST"] = str(entorno.dist_completo())

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.aws() == [], "una variable a medias debe fallar antes de cualquier llamada"
    assert entorno.npm() == []


# ---------------------------------------------------------------------------
# 3. Valores inválidos: código 2 antes de cualquier llamada
# ---------------------------------------------------------------------------
VALORES_INVALIDOS = [
    pytest.param("otro-bucket", DISTRIBUCION, id="bucket sin prefijo finanzas-web-"),
    pytest.param("finanzas-web-79d2d087/x", DISTRIBUCION, id="bucket con barra"),
    pytest.param("finanzas-web-79d2d087;ls", DISTRIBUCION, id="bucket con punto y coma"),
    pytest.param("finanzas-web-79d2d087 x", DISTRIBUCION, id="bucket con espacio"),
    pytest.param("finanzas-web-79d2d087\nx", DISTRIBUCION, id="bucket con salto de línea"),
    pytest.param("finanzas-web-79d2d087\n", DISTRIBUCION, id="bucket con salto final"),
    pytest.param("finanzas-web-AB1", DISTRIBUCION, id="bucket con mayúsculas"),
    pytest.param("finanzas-web-ab", DISTRIBUCION, id="bucket demasiado corto"),
    pytest.param("finanzas-web-" + "a" * 41, DISTRIBUCION, id="bucket demasiado largo"),
    pytest.param(BUCKET, "e11jg4xwc1zg0q", id="distribución en minúsculas"),
    pytest.param(BUCKET, "E11JG4XWC1ZG0Q ", id="distribución con espacio final"),
    pytest.param(BUCKET, "E11JG4XWC1ZG0Q\n", id="distribución con salto final"),
    pytest.param(BUCKET, "E11JG4XWC1ZG0Q;ls", id="distribución con punto y coma"),
    pytest.param(BUCKET, "E1", id="distribución demasiado corta"),
    pytest.param(BUCKET, "X11JG4XWC1ZG0Q", id="distribución que no empieza por E"),
    pytest.param("", DISTRIBUCION, id="bucket vacío"),
    pytest.param(BUCKET, "", id="distribución vacía"),
]


@pytest.mark.parametrize(("bucket", "distribucion"), VALORES_INVALIDOS)
def test_un_valor_invalido_falla_antes_de_llamar_a_aws(
    tmp_path: Path, bucket: str, distribucion: str
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = {
        "WEB_BUCKET": bucket,
        "WEB_DISTRIBUCION": distribucion,
        "WEB_DIST": str(entorno.dist_completo()),
        **CI,
    }

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.aws() == [], "un valor raro debe rechazarse antes de cualquier llamada a aws"
    assert entorno.npm() == []


# ---------------------------------------------------------------------------
# 4. WEB_DIST incompleto
# ---------------------------------------------------------------------------
def dist_incompleto(tmp_path: Path, caso: str) -> str:
    dist = tmp_path / "dist-roto"
    if caso == "no existe":
        return str(dist)
    dist.mkdir()
    if caso in ("solo index.html", "solo index.html y un archivo suelto"):
        (dist / "index.html").write_text("<html></html>", encoding="utf-8")
    if caso == "solo assets":
        (dist / "assets").mkdir()
        (dist / "assets" / "x.js").write_text("x", encoding="utf-8")
    return str(dist)


@pytest.mark.parametrize("caso", ["no existe", "vacío", "solo index.html", "solo assets"])
def test_un_web_dist_incompleto_falla_sin_subir_nada(tmp_path: Path, caso: str) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = {
        "WEB_BUCKET": BUCKET,
        "WEB_DISTRIBUCION": DISTRIBUCION,
        "WEB_DIST": dist_incompleto(tmp_path, caso),
        **CI,
    }

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode != 0, f"WEB_DIST {caso} debe ser un error\n" + resumen(
        resultado, entorno
    )
    ordenes = [orden(a) for a in entorno.aws()]
    assert ("s3api", "list-buckets") not in ordenes, "con destino explícito no descubre buckets"
    subidas = subidas_o_invalidaciones(entorno.aws())
    assert not subidas, f"con WEB_DIST {caso} no debe subir ni invalidar nada: {subidas}"
    assert entorno.npm() == []


# ---------------------------------------------------------------------------
# 5 y 6. Modo local: descubre el bucket de producción
# ---------------------------------------------------------------------------
def test_el_modo_local_elige_el_bucket_de_produccion_con_el_perfil_finanzas(
    tmp_path: Path,
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar({})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    llamadas = entorno.aws()
    assert ("s3api", "list-buckets") in [orden(a) for a in llamadas], "debe descubrir el bucket"
    sin_perfil = [a for a in llamadas if valor_de(a, "--profile") != "finanzas"]
    assert not sin_perfil, f"en modo local toda llamada lleva --profile finanzas: {sin_perfil}"
    destinos = [a for a in llamadas if orden(a)[0] == "s3"]
    assert destinos, "debe subir la web"
    for llamada in destinos:
        assert any(f"s3://{BUCKET_PRODUCCION}/" in argumento for argumento in llamada), (
            f"debe subir al bucket de producción {BUCKET_PRODUCCION}: {llamada}"
        )
        assert not any("staging" in argumento for argumento in llamada), (
            f"el bucket de staging no debe encajar en el modo local: {llamada}"
        )
    assert len(entorno.npm()) == 1, "en modo local construye la web"


def test_el_modo_local_con_dos_buckets_de_produccion_falla(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, f"{BUCKET_PRODUCCION} finanzas-web-0badc0de")

    resultado = entorno.ejecutar({})

    assert resultado.returncode != 0, resumen(resultado, entorno)
    assert "hay 2" in resultado.stderr, f"el error debe decir 'hay 2': {resultado.stderr}"
    subidas = subidas_o_invalidaciones(entorno.aws())
    assert not subidas, f"con dos buckets de producción no debe subir nada: {subidas}"


# ---------------------------------------------------------------------------
# 7. VITE_* : las tres o ninguna, solo si construye
# ---------------------------------------------------------------------------
DESTINO = {"WEB_BUCKET": BUCKET, "WEB_DISTRIBUCION": DISTRIBUCION, **CI}
VITE = {
    "VITE_API_URL": URL_API,
    "VITE_COGNITO_USER_POOL_ID": POOL,
    "VITE_COGNITO_CLIENTE_ID": CLIENTE,
}


@pytest.mark.parametrize(
    "presentes",
    [
        ["VITE_API_URL"],
        ["VITE_COGNITO_USER_POOL_ID"],
        ["VITE_COGNITO_CLIENTE_ID"],
        ["VITE_API_URL", "VITE_COGNITO_USER_POOL_ID"],
        ["VITE_COGNITO_USER_POOL_ID", "VITE_COGNITO_CLIENTE_ID"],
    ],
    ids=["solo API", "solo pool", "solo cliente", "API y pool", "pool y cliente"],
)
def test_vite_a_medias_sin_web_dist_falla_antes_de_construir(
    tmp_path: Path, presentes: list[str]
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = {**DESTINO, **{clave: VITE[clave] for clave in presentes}}

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.npm() == [], "con VITE_* a medias no debe construir"
    assert entorno.aws() == [], "con VITE_* a medias no debe llamar a aws"


@pytest.mark.parametrize(
    ("clave", "valor"),
    [
        ("VITE_API_URL", "http://abc123def4.execute-api.eu-south-2.amazonaws.com"),
        ("VITE_API_URL", "https://abc123def4.execute-api.eu-west-1.amazonaws.com"),
        ("VITE_API_URL", "https://evil.example.com"),
        ("VITE_COGNITO_USER_POOL_ID", "us-east-1_AbCdEf123"),
        ("VITE_COGNITO_USER_POOL_ID", "eu-south-2_Ab;ls"),
        ("VITE_COGNITO_CLIENTE_ID", "CORTO"),
        ("VITE_COGNITO_CLIENTE_ID", "abcdefghij0123456789klmnop;ls"),
    ],
)
def test_vite_con_un_valor_raro_falla_antes_de_construir(
    tmp_path: Path, clave: str, valor: str
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = {**DESTINO, **VITE, clave: valor}

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.npm() == [], f"{clave} con un valor raro no debe llegar a construir"


def test_con_las_tres_vite_construye_con_ellas_sin_llamar_a_config_frontend(
    tmp_path: Path,
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS, config_centinela=True)

    entorno.ejecutar({**DESTINO, **VITE})  # el código de salida no se comprueba

    npm = entorno.npm()
    assert len(npm) == 1 and "build" in npm[0], f"debe construir una vez con `build`: {npm}"
    recibido = entorno.entorno_de_npm()
    for clave, valor in VITE.items():
        assert f"{clave}={valor}" in recibido, f"el build debe recibir {clave}: {recibido}"
    assert not (entorno.registro / "config-ejecutado").exists(), (
        "con las tres VITE_* no debe ejecutar scripts/config-frontend.sh"
    )
    consultas = [orden(a) for a in entorno.aws() if orden(a)[0] in ("apigatewayv2", "cognito-idp")]
    assert not consultas, f"no debe consultar la API ni Cognito: {consultas}"


# ---------------------------------------------------------------------------
# 8. AWS_PERFIL: sin definir o `finanzas`; vacío solo en GitHub Actions
# ---------------------------------------------------------------------------
def con_dist(entorno: Entorno, **extra: str) -> dict[str, str]:
    return {
        "WEB_BUCKET": BUCKET,
        "WEB_DISTRIBUCION": DISTRIBUCION,
        "WEB_DIST": str(entorno.dist_completo()),
        **extra,
    }


@pytest.mark.parametrize(
    "extra",
    [
        pytest.param({}, id="sin definir"),
        pytest.param({"AWS_PERFIL": "finanzas"}, id="finanzas"),
        pytest.param({"AWS_PERFIL": "finanzas", "GITHUB_ACTIONS": "true"}, id="finanzas en CI"),
        pytest.param({"GITHUB_ACTIONS": "true"}, id="sin definir en CI"),
    ],
)
def test_aws_perfil_sin_definir_o_finanzas_usa_el_perfil_finanzas(
    tmp_path: Path, extra: dict[str, str]
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar(con_dist(entorno, **extra))

    assert resultado.returncode == 0, resumen(resultado, entorno)
    llamadas = entorno.aws()
    assert llamadas, "debe llamar a aws"
    sin_perfil = [a for a in llamadas if valor_de(a, "--profile") != "finanzas"]
    assert not sin_perfil, f"toda llamada lleva --profile finanzas: {sin_perfil}"


@pytest.mark.parametrize(
    "extra",
    [
        pytest.param({"AWS_PERFIL": "otro"}, id="otro perfil"),
        pytest.param({"AWS_PERFIL": "default"}, id="default"),
        pytest.param({"AWS_PERFIL": "FINANZAS"}, id="finanzas en mayúsculas"),
        pytest.param({"AWS_PERFIL": "finanzas "}, id="finanzas con espacio"),
        pytest.param({"AWS_PERFIL": ""}, id="vacío fuera de GitHub Actions"),
        pytest.param({"AWS_PERFIL": "", "GITHUB_ACTIONS": "false"}, id="vacío con false"),
        pytest.param({"AWS_PERFIL": "", "GITHUB_ACTIONS": "1"}, id="vacío con GITHUB_ACTIONS=1"),
        pytest.param({"AWS_PERFIL": "", "GITHUB_ACTIONS": "TRUE"}, id="vacío con TRUE"),
        pytest.param({"AWS_PERFIL": "", "GITHUB_ACTIONS": ""}, id="vacío con GITHUB_ACTIONS vacío"),
        pytest.param({"AWS_PERFIL": "otro", "GITHUB_ACTIONS": "true"}, id="otro perfil en CI"),
        pytest.param({"AWS_PERFIL": "default", "GITHUB_ACTIONS": "true"}, id="default en CI"),
    ],
)
def test_aws_perfil_no_admitido_falla_con_2_sin_llamar_a_aws(
    tmp_path: Path, extra: dict[str, str]
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar(con_dist(entorno, **extra))

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.aws() == [], "un AWS_PERFIL no admitido debe fallar antes de llamar a aws"
    assert entorno.npm() == []


# ---------------------------------------------------------------------------
# 9. Valores vacíos
# ---------------------------------------------------------------------------
def test_un_web_dist_vacio_falla_con_2_sin_llamar_a_aws_ni_construir(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = {"WEB_BUCKET": BUCKET, "WEB_DISTRIBUCION": DISTRIBUCION, "WEB_DIST": "", **CI}

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.aws() == [], "WEB_DIST vacío no es 'sin definir': debe fallar sin llamar a aws"
    assert entorno.npm() == [], "WEB_DIST vacío no debe caer en construir la web"


@pytest.mark.parametrize("vacia", sorted(VITE))
def test_una_vite_vacia_falla_antes_de_construir(tmp_path: Path, vacia: str) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar({**DESTINO, **VITE, vacia: ""})

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.npm() == [], f"{vacia} vacía no debe llegar a construir"
    assert entorno.aws() == []


# ---------------------------------------------------------------------------
# 10. Archivos sueltos de la raíz de dist/ (los de frontend/public/)
# ---------------------------------------------------------------------------
def test_los_archivos_sueltos_se_suben_sin_hash_con_no_cache_antes_de_index(
    tmp_path: Path,
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    dist = entorno.dist_completo((SUELTO, OTRO_SUELTO))

    resultado = entorno.ejecutar({**DESTINO, "WEB_DIST": str(dist)})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    llamadas = entorno.aws()
    subidos = archivos_sueltos_subidos(llamadas, dist)
    assert sorted(subidos) == sorted([SUELTO, OTRO_SUELTO]), f"se suben: {sorted(subidos)}"
    for nombre, llamada in subidos.items():
        cache = valor_de(llamada, "--cache-control") or ""
        assert cache == "no-cache", f"{nombre}: su nombre no lleva hash, `no-cache`, no `{cache}`"
        assert "immutable" not in cache
    assert secuencia(llamadas, dist) == ETAPAS, f"orden: {secuencia(llamadas, dist)}"


def test_el_borrado_de_assets_viejos_no_toca_index_ni_assets_nuevos(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    dist = entorno.dist_completo((SUELTO,))

    resultado = entorno.ejecutar({**DESTINO, "WEB_DIST": str(dist)})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    for llamada in entorno.aws():
        if "--delete" not in llamada:
            continue
        origen = Path(llamada[2]).resolve()
        destino = llamada[3]
        if origen == dist / "assets":
            assert destino == f"s3://{BUCKET}/assets", f"borra fuera de assets/: {llamada}"
        else:
            assert excluye(llamada, "index.html"), f"--delete podría borrar index.html: {llamada}"
            assert excluye(llamada, "assets/x.js"), f"--delete podría borrar assets/: {llamada}"


def test_sin_archivos_sueltos_no_hay_paso_extra(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    dist = entorno.dist_completo(())

    resultado = entorno.ejecutar({**DESTINO, "WEB_DIST": str(dist)})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    llamadas = entorno.aws()
    assert secuencia(llamadas, dist) == ["assets", "index", "borrar", "invalidar"]
    assert archivos_sueltos_subidos(llamadas, dist) == {}


def test_el_modo_local_sube_tambien_los_archivos_sueltos_del_build(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar({})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    dist = (entorno.repo / "frontend" / "dist").resolve()
    llamadas = entorno.aws()
    subidos = archivos_sueltos_subidos(llamadas, dist, BUCKET_PRODUCCION)
    assert list(subidos) == [SUELTO], f"el build deja {SUELTO} en dist/: {sorted(subidos)}"
    assert valor_de(subidos[SUELTO], "--cache-control") == "no-cache"
    assert secuencia(llamadas, dist) == ETAPAS, f"orden: {secuencia(llamadas, dist)}"


# ---------------------------------------------------------------------------
# 11. La numeración de los pasos de la cabecera coincide con la de los `echo` de progreso
# ---------------------------------------------------------------------------
def numeros_de_pasos() -> tuple[list[int], list[int]]:
    """Números de los pasos de la cabecera (`# N. ...`) y de los `echo "N. ..."` del script.

    El paso 2 tiene dos `echo` (con WEB_DIST y sin él): cuentan como un solo paso.
    """
    lineas = (RAIZ / "scripts" / "deploy-frontend.sh").read_text(encoding="utf-8").splitlines()
    en_cabecera = (re.match(r"^# (\d+)\. ", linea) for linea in lineas)
    en_progreso = (re.match(r'^\s*echo "(\d+)\. ', linea) for linea in lineas)
    cabecera = {int(m.group(1)) for m in en_cabecera if m}
    progreso = {int(m.group(1)) for m in en_progreso if m}
    return sorted(cabecera), sorted(progreso)


# ---------------------------------------------------------------------------
# 12. Distintivo de staging (mejora 03, plan 5.2.4 y test E6; ADR 0033, enmienda)
#     VITE_ENTORNO la fija el script según el destino, y una guarda impide subir a producción
#     un index.html marcado como staging.
# ---------------------------------------------------------------------------
MARCA = 'data-entorno="staging"'
INDEX_STAGING = f'<html lang="es" {MARCA}></html>'
INDEX_PRODUCCION = '<html lang="es"></html>'
# La misma marca escrita de otras formas válidas en HTML: un minificador puede quitar las comillas
# del atributo, y las comillas simples y los espacios junto al `=` son HTML correcto.
INDEX_STAGING_ALTERNATIVOS = [
    pytest.param("<html lang=es data-entorno=staging></html>", id="sin comillas"),
    pytest.param("<html data-entorno=staging lang=es>", id="sin comillas y sin cierre de etiqueta"),
    pytest.param("<html lang='es' data-entorno='staging'></html>", id="comillas simples"),
    pytest.param('<html lang="es" data-entorno = "staging"></html>', id="espacios junto al igual"),
    pytest.param("<html lang=es data-entorno=staging\n></html>", id="sin comillas y salto"),
    # Revisor, segunda pasada: la marca pegada al atributo anterior (un minificador quita el espacio
    # tras unas comillas) y el nombre del atributo en mayúsculas (los nombres de atributo HTML no
    # distinguen mayúsculas).
    pytest.param('<html lang="es"data-entorno="staging"></html>', id="pegada al atributo anterior"),
    pytest.param('<html lang="es" DATA-ENTORNO="staging"></html>', id="nombre en mayúsculas"),
    pytest.param("<html lang=es Data-Entorno=staging></html>", id="mayúsculas mixtas sin comillas"),
]
DESTINO_PRODUCCION = {"WEB_BUCKET": BUCKET_PRODUCCION, "WEB_DISTRIBUCION": DISTRIBUCION, **CI}
# El texto propio del error de la guarda (scripts/deploy-frontend.sh, `no_es_de_staging`).
MENSAJE_DE_LA_GUARDA = "no se sube a producción"


def variable_de_npm(entorno: Entorno) -> list[str]:
    """Las líneas `VITE_ENTORNO=...` que vio el `npm` falso (una por cada build)."""
    return [linea for linea in entorno.entorno_de_npm() if linea.startswith("VITE_ENTORNO=")]


@pytest.mark.parametrize(
    "index",
    [
        pytest.param(INDEX_STAGING, id="marca tras lang"),
        pytest.param(f'<html {MARCA} lang="es"></html>', id="marca antes de lang"),
        pytest.param(
            f'<!doctype html>\n<html\n  lang="es"\n  {MARCA}\n>\n<head></head></html>',
            id="etiqueta en varias líneas",
        ),
    ],
)
def test_un_web_dist_de_staging_hacia_produccion_sale_con_2_sin_llamar_a_aws(
    tmp_path: Path, index: str
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = {**DESTINO_PRODUCCION, "WEB_DIST": str(entorno.dist_completo(index=index))}

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.aws() == [], "la guarda debe saltar antes de cualquier llamada a aws"
    assert entorno.npm() == []
    assert MENSAJE_DE_LA_GUARDA in resultado.stderr, f"debe decir por qué: {resultado.stderr}"


@pytest.mark.parametrize("index", INDEX_STAGING_ALTERNATIVOS)
def test_la_guarda_con_web_dist_ve_la_marca_sin_comillas_o_con_comillas_simples(
    tmp_path: Path, index: str
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = {**DESTINO_PRODUCCION, "WEB_DIST": str(entorno.dist_completo(index=index))}

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.aws() == [], "la guarda debe saltar antes de cualquier llamada a aws"
    assert entorno.npm() == []
    assert MENSAJE_DE_LA_GUARDA in resultado.stderr, f"debe decir por qué: {resultado.stderr}"


@pytest.mark.parametrize("index", INDEX_STAGING_ALTERNATIVOS)
def test_un_index_de_staging_en_otra_forma_hacia_staging_se_sube(
    tmp_path: Path, index: str
) -> None:
    """La guarda es solo de producción: hacia staging la misma marca no estorba."""
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    dist = entorno.dist_completo(index=index)

    resultado = entorno.ejecutar({**DESTINO, "WEB_DIST": str(dist)})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    assert secuencia(entorno.aws(), dist) == ETAPAS


@pytest.mark.parametrize(
    "index",
    [
        pytest.param('<html lang="es" data-entorno="produccion"></html>', id="otro valor"),
        pytest.param("<html lang=es data-entorno=produccion></html>", id="otro valor sin comillas"),
        pytest.param('<html lang="es" data-otro="staging"></html>', id="otro atributo"),
        pytest.param('<html lang="es"data-otro="staging"></html>', id="otro atributo pegado"),
        pytest.param('<html DATA-ENTORNO="produccion"></html>', id="otro valor, nombre en mayús."),
    ],
)
def test_la_guarda_no_confunde_otros_valores_u_otros_atributos_con_la_marca(
    tmp_path: Path, index: str
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    dist = entorno.dist_completo(index=index)

    resultado = entorno.ejecutar({**DESTINO_PRODUCCION, "WEB_DIST": str(dist)})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    assert secuencia(entorno.aws(), dist) == ETAPAS


def test_un_web_dist_de_staging_sin_destino_explicito_tambien_es_produccion(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = {"WEB_DIST": str(entorno.dist_completo(index=INDEX_STAGING))}

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert entorno.aws() == [], "el destino por defecto es producción: debe saltar antes de aws"
    assert entorno.npm() == []


def test_un_web_dist_de_staging_hacia_staging_se_sube(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    dist = entorno.dist_completo(index=INDEX_STAGING)

    resultado = entorno.ejecutar({**DESTINO, "WEB_DIST": str(dist)})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    llamadas = entorno.aws()
    assert secuencia(llamadas, dist) == ETAPAS, f"orden: {secuencia(llamadas, dist)}"
    index = unica(llamadas, dist, "index")
    assert f"s3://{BUCKET}/index.html" in index
    assert MARCA in Path(index[2]).read_text(encoding="utf-8"), "se sube el index.html marcado"


def test_un_web_dist_sin_marca_hacia_produccion_se_sube(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    dist = entorno.dist_completo(index=INDEX_PRODUCCION)

    resultado = entorno.ejecutar({**DESTINO_PRODUCCION, "WEB_DIST": str(dist)})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    llamadas = entorno.aws()
    assert secuencia(llamadas, dist) == ETAPAS, f"orden: {secuencia(llamadas, dist)}"
    assert f"s3://{BUCKET_PRODUCCION}/index.html" in unica(llamadas, dist, "index")


def test_la_marca_en_un_asset_no_es_la_marca_de_index_html(tmp_path: Path) -> None:
    """La guarda mira el index.html, no todo el dist: el JS puede nombrar el atributo."""
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    js = f"el.getAttribute('data-entorno') // {MARCA}"
    dist = entorno.dist_completo(index=INDEX_PRODUCCION, js=js)

    resultado = entorno.ejecutar({**DESTINO_PRODUCCION, "WEB_DIST": str(dist)})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    assert secuencia(entorno.aws(), dist) == ETAPAS


@pytest.mark.parametrize("heredada", ["staging", "produccion", "Staging", "dev", ""])
@pytest.mark.parametrize(
    "destino",
    [
        pytest.param({}, id="modo local"),
        pytest.param({**DESTINO_PRODUCCION, **VITE}, id="bucket de producción y VITE_*"),
    ],
)
def test_al_construir_para_produccion_el_npm_no_recibe_vite_entorno(
    tmp_path: Path, destino: dict[str, str], heredada: str
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar({**destino, "VITE_ENTORNO": heredada})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    assert len(entorno.npm()) == 1, "debe construir"
    assert variable_de_npm(entorno) == ["VITE_ENTORNO=<sin definir>"], (
        "una VITE_ENTORNO olvidada en la terminal no debe llegar al build de producción: "
        f"{variable_de_npm(entorno)}"
    )


def test_al_construir_para_produccion_sin_vite_entorno_heredada_tampoco_la_recibe(
    tmp_path: Path,
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar({})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    assert variable_de_npm(entorno) == ["VITE_ENTORNO=<sin definir>"]


@pytest.mark.parametrize("heredada", [None, "staging", "produccion", "dev", ""])
def test_al_construir_para_staging_el_npm_recibe_vite_entorno_staging(
    tmp_path: Path, heredada: str | None
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    variables = {**DESTINO, **VITE}
    if heredada is not None:
        variables["VITE_ENTORNO"] = heredada

    resultado = entorno.ejecutar(variables)

    assert resultado.returncode == 0, resumen(resultado, entorno)
    assert len(entorno.npm()) == 1, "debe construir"
    assert variable_de_npm(entorno) == ["VITE_ENTORNO=staging"], (
        f"el build de staging recibe VITE_ENTORNO=staging, no {variable_de_npm(entorno)}"
    )


def test_el_build_de_staging_se_sube_con_su_marca(tmp_path: Path) -> None:
    """Un index.html marcado va a staging sin problema (la guarda es solo de producción)."""
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar({**DESTINO, **VITE, "FAKE_INDEX": INDEX_STAGING})

    assert resultado.returncode == 0, resumen(resultado, entorno)
    dist = (entorno.repo / "frontend" / "dist").resolve()
    assert secuencia(entorno.aws(), dist) == ETAPAS


@pytest.mark.parametrize(
    "destino",
    [
        pytest.param({}, id="modo local"),
        pytest.param({**DESTINO_PRODUCCION, **VITE}, id="bucket de producción y VITE_*"),
    ],
)
def test_un_build_marcado_hacia_produccion_sale_con_2_tras_construir_y_antes_de_subir(
    tmp_path: Path, destino: dict[str, str]
) -> None:
    """Un build que ignora VITE_ENTORNO y marca el HTML igualmente: la guarda lo atrapa."""
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar({**destino, "FAKE_INDEX": INDEX_STAGING})

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert len(entorno.npm()) == 1, "la guarda de después del build exige haber construido"
    subidas = subidas_o_invalidaciones(entorno.aws())
    assert not subidas, f"con un index.html de staging no debe subir ni invalidar nada: {subidas}"
    assert MENSAJE_DE_LA_GUARDA in resultado.stderr, f"debe decir por qué: {resultado.stderr}"


@pytest.mark.parametrize("index", INDEX_STAGING_ALTERNATIVOS)
@pytest.mark.parametrize(
    "destino",
    [
        pytest.param({}, id="modo local"),
        pytest.param({**DESTINO_PRODUCCION, **VITE}, id="bucket de producción y VITE_*"),
    ],
)
def test_la_guarda_tras_construir_ve_la_marca_sin_comillas_o_con_comillas_simples(
    tmp_path: Path, destino: dict[str, str], index: str
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)

    resultado = entorno.ejecutar({**destino, "FAKE_INDEX": index})

    assert resultado.returncode == 2, resumen(resultado, entorno)
    assert len(entorno.npm()) == 1, "la guarda de después del build exige haber construido"
    subidas = subidas_o_invalidaciones(entorno.aws())
    assert not subidas, f"con un index.html de staging no debe subir ni invalidar nada: {subidas}"
    assert MENSAJE_DE_LA_GUARDA in resultado.stderr, f"debe decir por qué: {resultado.stderr}"


# Un index.html que existe pero no se puede leer: `grep` falla con código 2 y la guarda no puede
# saber si lleva la marca. Ante la duda no sube (falla cerrada): código distinto de 0 y ninguna
# subida. `chmod 000` no impide leer a root: se salta, con el motivo a la vista.
SIN_LEER_COMO_ROOT = pytest.mark.skipif(
    os.geteuid() == 0,
    reason="como root, chmod 000 no impide leer el archivo: no se puede simular un index ilegible",
)


def dejar_ilegible(index: Path) -> None:
    index.chmod(0o000)
    if os.access(index, os.R_OK):
        index.chmod(0o644)
        pytest.skip("este sistema de archivos deja leer un archivo con permisos 000")


@SIN_LEER_COMO_ROOT
def test_un_index_ilegible_hacia_produccion_con_web_dist_no_deja_subir(tmp_path: Path) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    dist = entorno.dist_completo(index=INDEX_PRODUCCION)
    dejar_ilegible(dist / "index.html")
    try:
        resultado = entorno.ejecutar({**DESTINO_PRODUCCION, "WEB_DIST": str(dist)})
    finally:
        (dist / "index.html").chmod(0o644)

    assert resultado.returncode != 0, "un index.html ilegible no debe dar por buena la guarda\n" + (
        resumen(resultado, entorno)
    )
    subidas = subidas_o_invalidaciones(entorno.aws())
    assert not subidas, f"con un index.html ilegible no debe subir ni invalidar nada: {subidas}"


@SIN_LEER_COMO_ROOT
@pytest.mark.parametrize(
    "destino",
    [
        pytest.param({}, id="modo local"),
        pytest.param({**DESTINO_PRODUCCION, **VITE}, id="bucket de producción y VITE_*"),
    ],
)
def test_un_index_ilegible_tras_construir_hacia_produccion_no_deja_subir(
    tmp_path: Path, destino: dict[str, str]
) -> None:
    entorno = Entorno(tmp_path, DOS_BUCKETS)
    index = entorno.repo / "frontend" / "dist" / "index.html"
    try:
        resultado = entorno.ejecutar({**destino, "FAKE_INDEX_MODO": "000"})
    finally:
        if index.exists():
            index.chmod(0o644)

    assert len(entorno.npm()) == 1, "la guarda de después del build exige haber construido"
    assert resultado.returncode != 0, "un index.html ilegible no debe dar por buena la guarda\n" + (
        resumen(resultado, entorno)
    )
    subidas = subidas_o_invalidaciones(entorno.aws())
    assert not subidas, f"con un index.html ilegible no debe subir ni invalidar nada: {subidas}"


def test_la_cabecera_numera_los_pasos_igual_que_los_echo_de_progreso() -> None:
    cabecera, progreso = numeros_de_pasos()

    assert cabecera, "no encuentro los pasos numerados (`# 1. ...`) de la cabecera"
    assert progreso, 'no encuentro los `echo "1. ..."` de progreso'
    assert cabecera == list(range(1, len(cabecera) + 1)), f"cabecera mal numerada: {cabecera}"
    assert progreso == list(range(1, len(progreso) + 1)), f"echo mal numerados: {progreso}"
    assert cabecera == progreso, (
        f"la cabecera tiene {len(cabecera)} pasos y el script {len(progreso)} `echo` de progreso: "
        f"cabecera {cabecera}, echo {progreso}"
    )
