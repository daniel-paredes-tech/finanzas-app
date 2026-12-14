"""Las políticas de los roles de GitHub y los recursos de staging (mejora 02, ADR 0032 y 0033).

Cada comprobación es una función pura que devuelve una lista de errores. Los tests la aplican a
los JSON reales de infra/ y, para los casos límite, a un documento mutado en memoria. La cuenta,
el bucket y la distribución de producción se leen de infra/ (política del bucket de la web).
"""

import copy
import json
import re
from pathlib import Path
from typing import Any

import pytest

RAIZ = Path(__file__).resolve().parents[3]
INFRA = RAIZ / "infra"
POLITICAS = INFRA / "politicas"

# GitHub Actions firma el sub con los ID inmutables de la cuenta y del repositorio (hallazgo de
# CloudTrail, 14/12/2026): repo:<cuenta>@<id>/<repo>@<id>:ref:...
REPOSITORIO = "daniel-paredes-tech@257599433/finanzas-app@1478602538"
REPOSITORIO_SIN_ID = "daniel-paredes-tech/finanzas-app"
PROVEEDOR_SUB = "token.actions.githubusercontent.com:sub"
PROVEEDOR_AUD = "token.actions.githubusercontent.com:aud"
SUB_STAGING = f"repo:{REPOSITORIO}:ref:refs/heads/main"
SUB_PRODUCCION = f"repo:{REPOSITORIO}:ref:refs/tags/v*"
ACCIONES_PERMITIDAS = {
    "s3:ListBucket",
    "s3:PutObject",
    "s3:DeleteObject",
    "cloudfront:CreateInvalidation",
    "cloudfront:GetDistribution",
}
MARCADORES = ("<ID_OAC_STAGING>", "<ID_DISTRIBUCION_STAGING>", "<DOMINIO_STAGING>")
# IDs públicos de producción (están en infra/): el test comprueba que siguen coincidiendo.
BUCKET_PRODUCCION = "finanzas-web-79d2d087"
DISTRIBUCION_PRODUCCION = "E11JG4XWC1ZG0Q"

ARCHIVOS_NUEVOS = [
    "politicas/finanzas-github-staging/confianza.json",
    "politicas/finanzas-github-staging/permisos.json",
    "politicas/finanzas-github-produccion/confianza.json",
    "politicas/finanzas-github-produccion/permisos.json",
    "politicas/finanzas-web-staging-bucket/politica.json",
    "cloudfront/oac-staging.json",
    "cloudfront/distribucion-staging.json",
]


# ---------------------------------------------------------------------------
# Lectura
# ---------------------------------------------------------------------------
def leer_json(ruta: str) -> dict[str, Any]:
    archivo = INFRA / ruta
    if not archivo.is_file():
        pytest.fail(f"Falta infra/{ruta}: el implementador debe crearlo")
    try:
        datos: dict[str, Any] = json.loads(archivo.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        pytest.fail(f"infra/{ruta} no es JSON válido: {error}")
    return datos


def como_lista(valor: Any) -> list[Any]:
    return valor if isinstance(valor, list) else [valor]


def cuenta_de_produccion() -> str:
    politica = (INFRA / "politicas/finanzas-web-bucket/politica.json").read_text(encoding="utf-8")
    coincidencia = re.search(r"arn:aws:cloudfront::(\d{12}):distribution/", politica)
    assert coincidencia, "no encuentro la cuenta en la política del bucket de producción"
    return coincidencia.group(1)


CUENTA = cuenta_de_produccion()
PROVEEDOR = f"arn:aws:iam::{CUENTA}:oidc-provider/token.actions.githubusercontent.com"


# ---------------------------------------------------------------------------
# Confianza
# ---------------------------------------------------------------------------
def condiciones(documento: dict[str, Any]) -> dict[str, Any]:
    sentencia = documento["Statement"][0]
    return sentencia.get("Condition") or {}


def errores_confianza_comun(documento: dict[str, Any]) -> list[str]:
    errores = []
    sentencias = documento.get("Statement")
    if not isinstance(sentencias, list) or len(sentencias) != 1:
        return ["la confianza debe tener una sola sentencia"]
    sentencia = sentencias[0]
    if sentencia.get("Effect") != "Allow":
        errores.append("la sentencia debe ser Allow")
    if sentencia.get("Principal") != {"Federated": PROVEEDOR}:
        errores.append(f"Principal.Federated debe ser exactamente {PROVEEDOR}")
    if como_lista(sentencia.get("Action")) != ["sts:AssumeRoleWithWebIdentity"]:
        errores.append("Action debe ser exactamente sts:AssumeRoleWithWebIdentity")
    condicion = sentencia.get("Condition") or {}
    extras = set(condicion) - {"StringEquals", "StringLike"}
    if extras:
        errores.append(f"operadores de condición no permitidos: {sorted(extras)}")
    if (condicion.get("StringEquals") or {}).get(PROVEEDOR_AUD) != "sts.amazonaws.com":
        errores.append("StringEquals debe llevar aud = sts.amazonaws.com")
    if PROVEEDOR_AUD in (condicion.get("StringLike") or {}):
        errores.append("el aud no puede ir en StringLike")
    if "environment:" in json.dumps(documento):
        errores.append("la confianza nombra `environment:` (la confianza es por ref)")
    return errores


def errores_confianza_staging(documento: dict[str, Any]) -> list[str]:
    errores = errores_confianza_comun(documento)
    if errores and "una sola sentencia" in errores[0]:
        return errores
    condicion = condiciones(documento)
    if (condicion.get("StringEquals") or {}).get(PROVEEDOR_SUB) != SUB_STAGING:
        errores.append(f"StringEquals debe llevar sub = {SUB_STAGING}")
    if "StringLike" in condicion:
        errores.append("staging no debe usar StringLike")
    return errores


def errores_confianza_produccion(documento: dict[str, Any]) -> list[str]:
    errores = errores_confianza_comun(documento)
    if errores and "una sola sentencia" in errores[0]:
        return errores
    condicion = condiciones(documento)
    if (condicion.get("StringLike") or {}).get(PROVEEDOR_SUB) != SUB_PRODUCCION:
        errores.append(f"StringLike debe llevar sub = {SUB_PRODUCCION}")
    if PROVEEDOR_SUB in (condicion.get("StringEquals") or {}):
        errores.append("el sub no debe estar además en StringEquals")
    valores = [
        valor
        for operador in condicion.values()
        for clave, contenido in operador.items()
        for valor in como_lista(contenido)
    ]
    comodines = sum(valor.count("*") + valor.count("?") for valor in valores)
    if comodines != 1:
        errores.append(f"el único comodín permitido es el `*` final del sub (hay {comodines})")
    if not any(valor.endswith("refs/tags/v*") for valor in valores):
        errores.append("el comodín debe ir detrás de refs/tags/v")
    return errores


def confianza_base(operador: str, sub: str) -> dict[str, Any]:
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Federated": PROVEEDOR},
                "Action": "sts:AssumeRoleWithWebIdentity",
                "Condition": {
                    "StringEquals": {PROVEEDOR_AUD: "sts.amazonaws.com"},
                    operador: {PROVEEDOR_SUB: sub},
                },
            }
        ],
    }


def con_condicion(
    documento: dict[str, Any], operador: str, valores: dict[str, Any]
) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    copia["Statement"][0]["Condition"][operador] = valores
    return copia


def sin_aud(documento: dict[str, Any]) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    del copia["Statement"][0]["Condition"]["StringEquals"][PROVEEDOR_AUD]
    return copia


def con_aud(
    documento: dict[str, Any], valor: str, operador: str = "StringEquals"
) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    condicion = copia["Statement"][0]["Condition"]
    if operador == "StringEquals":
        condicion["StringEquals"][PROVEEDOR_AUD] = valor
    else:
        del condicion["StringEquals"][PROVEEDOR_AUD]
        condicion[operador] = {**condicion.get(operador, {}), PROVEEDOR_AUD: valor}
    return copia


def con_sentencia(documento: dict[str, Any], **cambios: Any) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    copia["Statement"][0].update(cambios)
    return copia


def con_sentencia_extra(documento: dict[str, Any]) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    copia["Statement"].append(copy.deepcopy(copia["Statement"][0]))
    return copia


def con_operador_renombrado(documento: dict[str, Any], viejo: str, nuevo: str) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    condicion = copia["Statement"][0]["Condition"]
    condicion[nuevo] = condicion.pop(viejo)
    return copia


CONFIANZA_STAGING = confianza_base("StringEquals", SUB_STAGING)
CONFIANZA_STAGING["Statement"][0]["Condition"] = {
    "StringEquals": {PROVEEDOR_AUD: "sts.amazonaws.com", PROVEEDOR_SUB: SUB_STAGING}
}
CONFIANZA_PRODUCCION = confianza_base("StringLike", SUB_PRODUCCION)


def variantes_comunes(base: dict[str, Any]) -> list[Any]:
    """Casos límite comunes a las dos confianzas."""
    return [
        pytest.param(sin_aud(base), id="sin aud"),
        pytest.param(con_aud(base, "sts.*"), id="aud con comodín"),
        pytest.param(con_aud(base, "sts.amazonaws.com", "StringLike"), id="aud en StringLike"),
        pytest.param(con_aud(base, "otra.audiencia.com"), id="otra audiencia"),
        pytest.param(
            con_operador_renombrado(base, "StringEquals", "ForAnyValue:StringEquals"),
            id="ForAnyValue",
        ),
        pytest.param(con_sentencia(base, Action="sts:AssumeRole"), id="Action sts:AssumeRole"),
        pytest.param(
            con_sentencia(base, Action=["sts:AssumeRoleWithWebIdentity", "sts:TagSession"]),
            id="Action con acciones de más",
        ),
        pytest.param(
            con_sentencia(base, Principal={"Federated": PROVEEDOR.replace(CUENTA, "0" * 12)}),
            id="proveedor de otra cuenta",
        ),
        pytest.param(con_sentencia(base, Principal={"AWS": "*"}), id="Principal AWS *"),
        pytest.param(con_sentencia(base, Effect="Deny"), id="Effect Deny"),
        pytest.param(con_sentencia_extra(base), id="dos sentencias"),
    ]


@pytest.mark.parametrize("documento", variantes_comunes(CONFIANZA_STAGING))
def test_la_confianza_de_staging_rechaza_los_casos_limite_comunes(
    documento: dict[str, Any],
) -> None:
    assert errores_confianza_staging(documento)


@pytest.mark.parametrize("documento", variantes_comunes(CONFIANZA_PRODUCCION))
def test_la_confianza_de_produccion_rechaza_los_casos_limite_comunes(
    documento: dict[str, Any],
) -> None:
    assert errores_confianza_produccion(documento)


def subs_de_staging_invalidos() -> list[Any]:
    base = CONFIANZA_STAGING
    return [
        pytest.param(
            con_condicion(
                base,
                "StringEquals",
                {PROVEEDOR_AUD: "sts.amazonaws.com", PROVEEDOR_SUB: valor},
            ),
            id=descripcion,
        )
        for descripcion, valor in [
            ("rama con comodín refs/heads/*", f"repo:{REPOSITORIO}:ref:refs/heads/*"),
            ("otro repositorio", "repo:otra-persona@1/finanzas-app@2:ref:refs/heads/main"),
            ("formato antiguo sin ID", f"repo:{REPOSITORIO_SIN_ID}:ref:refs/heads/main"),
            (
                "ID de repositorio distinto (repositorio recreado)",
                "repo:daniel-paredes-tech@257599433/finanzas-app@1:ref:refs/heads/main",
            ),
            (
                "ID de cuenta distinto",
                "repo:daniel-paredes-tech@1/finanzas-app@1478602538:ref:refs/heads/main",
            ),
            ("otra rama", f"repo:{REPOSITORIO}:ref:refs/heads/develop"),
            (
                "mayúsculas en usuario",
                "repo:Daniel-Paredes-Tech@257599433/finanzas-app@1478602538:ref:refs/heads/main",
            ),
            (
                "mayúsculas en repo",
                "repo:daniel-paredes-tech@257599433/Finanzas-App@1478602538:ref:refs/heads/main",
            ),
            ("mayúsculas en la rama", f"repo:{REPOSITORIO}:ref:refs/heads/Main"),
            ("environment", f"repo:{REPOSITORIO}:environment:staging"),
            ("pull_request", f"repo:{REPOSITORIO}:pull_request"),
            ("etiqueta", SUB_PRODUCCION),
        ]
    ]


@pytest.mark.parametrize("documento", subs_de_staging_invalidos())
def test_la_confianza_de_staging_rechaza_subs_invalidos(documento: dict[str, Any]) -> None:
    assert errores_confianza_staging(documento)


def test_la_confianza_de_staging_rechaza_stringlike() -> None:
    documento = confianza_base("StringLike", SUB_STAGING)
    assert errores_confianza_staging(documento)


def subs_de_produccion_invalidos() -> list[Any]:
    base = CONFIANZA_PRODUCCION
    casos = [
        ("refs/tags/*", f"repo:{REPOSITORIO}:ref:refs/tags/*"),
        ("refs/*", f"repo:{REPOSITORIO}:ref:refs/*"),
        ("todo el repositorio", f"repo:{REPOSITORIO}:*"),
        ("todos los repositorios del usuario", "repo:daniel-paredes-tech@257599433/*"),
        ("formato antiguo sin ID", f"repo:{REPOSITORIO_SIN_ID}:ref:refs/tags/v*"),
        (
            "ID de repositorio distinto (repositorio recreado)",
            "repo:daniel-paredes-tech@257599433/finanzas-app@1:ref:refs/tags/v*",
        ),
        (
            "ID de cuenta distinto",
            "repo:daniel-paredes-tech@1/finanzas-app@1478602538:ref:refs/tags/v*",
        ),
        ("environment:produccion", f"repo:{REPOSITORIO}:environment:produccion"),
        ("rama main", f"repo:{REPOSITORIO}:ref:refs/heads/main"),
        ("comodín extra en el medio", f"repo:{REPOSITORIO}:ref:refs/*/v*"),
        ("interrogación", f"repo:{REPOSITORIO}:ref:refs/tags/v?"),
        ("otro repositorio", "repo:otra-persona@1/finanzas-app@2:ref:refs/tags/v*"),
        ("mayúsculas distintas", f"repo:{REPOSITORIO}:ref:refs/tags/V*"),
        ("sin comodín", f"repo:{REPOSITORIO}:ref:refs/tags/v1.0.0"),
    ]
    return [
        pytest.param(con_condicion(base, "StringLike", {PROVEEDOR_SUB: valor}), id=descripcion)
        for descripcion, valor in casos
    ]


@pytest.mark.parametrize("documento", subs_de_produccion_invalidos())
def test_la_confianza_de_produccion_rechaza_subs_invalidos(documento: dict[str, Any]) -> None:
    assert errores_confianza_produccion(documento)


def test_la_confianza_de_produccion_rechaza_el_sub_tambien_en_stringequals() -> None:
    documento = copy.deepcopy(CONFIANZA_PRODUCCION)
    documento["Statement"][0]["Condition"]["StringEquals"][PROVEEDOR_SUB] = SUB_PRODUCCION
    assert errores_confianza_produccion(documento)


def test_la_confianza_de_produccion_rechaza_un_comodin_en_otra_condicion() -> None:
    documento = copy.deepcopy(CONFIANZA_PRODUCCION)
    documento["Statement"][0]["Condition"]["StringLike"]["aws:RequestTag/x"] = "a*"
    assert errores_confianza_produccion(documento)


def test_los_ejemplos_validos_de_confianza_pasan() -> None:
    assert errores_confianza_staging(CONFIANZA_STAGING) == []
    assert errores_confianza_produccion(CONFIANZA_PRODUCCION) == []


@pytest.mark.parametrize("entorno", ["staging", "produccion"])
def test_la_confianza_real_no_usa_el_sub_sin_id(entorno: str) -> None:
    documento = leer_json(f"politicas/finanzas-github-{entorno}/confianza.json")
    texto = json.dumps(documento)
    assert f"repo:{REPOSITORIO_SIN_ID}:" not in texto, (
        "el sub no puede ir sin ID: GitHub Actions firma el token con los ID inmutables de la "
        f"cuenta y del repositorio (repo:{REPOSITORIO}:...), y con el formato antiguo STS "
        "devuelve AccessDenied. Los ID además protegen frente a que alguien recree un "
        "repositorio con el mismo nombre."
    )
    assert f"repo:{REPOSITORIO}:" in texto, f"falta el sub con ID: repo:{REPOSITORIO}:..."


def test_la_confianza_de_staging_real() -> None:
    documento = leer_json("politicas/finanzas-github-staging/confianza.json")
    errores = errores_confianza_staging(documento)
    assert not errores, "\n".join(errores)


def test_la_confianza_de_produccion_real() -> None:
    documento = leer_json("politicas/finanzas-github-produccion/confianza.json")
    errores = errores_confianza_produccion(documento)
    assert not errores, "\n".join(errores)


# ---------------------------------------------------------------------------
# Permisos
# ---------------------------------------------------------------------------
def arn_bucket(bucket: str) -> str:
    return f"arn:aws:s3:::{bucket}"


def arn_distribucion(distribucion: str) -> str:
    return f"arn:aws:cloudfront::{CUENTA}:distribution/{distribucion}"


def errores_permisos(documento: dict[str, Any], bucket: str, distribucion: str) -> list[str]:
    errores = []
    esperado = {
        "s3:ListBucket": [arn_bucket(bucket)],
        "s3:PutObject": [arn_bucket(bucket) + "/*"],
        "s3:DeleteObject": [arn_bucket(bucket) + "/*"],
        "cloudfront:CreateInvalidation": [arn_distribucion(distribucion)],
        "cloudfront:GetDistribution": [arn_distribucion(distribucion)],
    }
    vistas: set[str] = set()
    for sentencia in documento.get("Statement", []):
        if sentencia.get("Effect") != "Allow":
            errores.append("todas las sentencias deben ser Allow")
        acciones = como_lista(sentencia.get("Action"))
        recursos = como_lista(sentencia.get("Resource"))
        for texto in [*acciones, *recursos]:
            if "*" in texto.replace("/*", "") or "?" in texto:
                errores.append(f"comodín no permitido en {texto}")
        for accion in acciones:
            vistas.add(accion)
            if accion not in ACCIONES_PERMITIDAS:
                errores.append(f"acción no permitida: {accion}")
            elif sorted(recursos) != esperado[accion]:
                errores.append(f"{accion} solo sobre {esperado[accion]}, no sobre {recursos}")
    faltan = ACCIONES_PERMITIDAS - vistas
    if faltan:
        errores.append(f"faltan acciones: {sorted(faltan)}")
    return errores


def permisos_base(bucket: str, distribucion: str) -> dict[str, Any]:
    return {
        "Version": "2012-10-17",
        "Statement": [
            {
                "Effect": "Allow",
                "Action": "s3:ListBucket",
                "Resource": arn_bucket(bucket),
            },
            {
                "Effect": "Allow",
                "Action": ["s3:PutObject", "s3:DeleteObject"],
                "Resource": arn_bucket(bucket) + "/*",
            },
            {
                "Effect": "Allow",
                "Action": ["cloudfront:CreateInvalidation", "cloudfront:GetDistribution"],
                "Resource": arn_distribucion(distribucion),
            },
        ],
    }


BASE_PERMISOS = permisos_base("finanzas-web-staging-1a2b3c4d", "E1A2B3C4D5E6F7")


def cambiar(documento: dict[str, Any], indice: int, **cambios: Any) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    copia["Statement"][indice].update(cambios)
    return copia


def quitar(documento: dict[str, Any], indice: int) -> dict[str, Any]:
    copia = copy.deepcopy(documento)
    del copia["Statement"][indice]
    return copia


PERMISOS_INVALIDOS = [
    pytest.param(cambiar(BASE_PERMISOS, 0, Action="s3:*"), id="s3:*"),
    pytest.param(cambiar(BASE_PERMISOS, 0, Action="*"), id="Action *"),
    pytest.param(cambiar(BASE_PERMISOS, 0, Resource="*"), id="Resource * en ListBucket"),
    pytest.param(
        cambiar(BASE_PERMISOS, 2, Resource=arn_distribucion("*")), id="distribuciones con comodín"
    ),
    pytest.param(cambiar(BASE_PERMISOS, 0, Action="s3:Get?bject"), id="interrogación en Action"),
    pytest.param(cambiar(BASE_PERMISOS, 0, Action="s3:GetObject"), id="s3:GetObject"),
    pytest.param(cambiar(BASE_PERMISOS, 0, Action="s3:ListAllMyBuckets"), id="ListAllMyBuckets"),
    pytest.param(
        cambiar(BASE_PERMISOS, 1, Action=["s3:PutObject", "s3:AbortMultipartUpload"]),
        id="AbortMultipartUpload",
    ),
    pytest.param(
        cambiar(BASE_PERMISOS, 2, Action=["cloudfront:GetDistribution", "cloudfront:List*"]),
        id="List* de CloudFront",
    ),
    pytest.param(
        cambiar(BASE_PERMISOS, 0, Resource=arn_bucket("finanzas-web-staging-1a2b3c4d") + "/*"),
        id="ListBucket sobre bucket/*",
    ),
    pytest.param(
        cambiar(BASE_PERMISOS, 1, Resource=arn_bucket("finanzas-web-staging-1a2b3c4d")),
        id="Put y Delete sobre el bucket sin /*",
    ),
    pytest.param(
        cambiar(BASE_PERMISOS, 1, Resource=arn_bucket(BUCKET_PRODUCCION) + "/*"),
        id="escritura en otro bucket",
    ),
    pytest.param(
        cambiar(
            BASE_PERMISOS,
            2,
            Resource=[arn_distribucion("E1A2B3C4D5E6F7"), arn_distribucion("E2A2B3C4D5E6F7")],
        ),
        id="dos distribuciones",
    ),
    pytest.param(cambiar(BASE_PERMISOS, 0, Effect="Deny"), id="Effect Deny"),
    pytest.param(quitar(BASE_PERMISOS, 2), id="faltan los permisos de CloudFront"),
    pytest.param(cambiar(BASE_PERMISOS, 1, Action=["s3:PutObject"]), id="falta s3:DeleteObject"),
]


@pytest.mark.parametrize("documento", PERMISOS_INVALIDOS)
def test_los_permisos_rechazan_los_casos_limite(documento: dict[str, Any]) -> None:
    errores = errores_permisos(documento, "finanzas-web-staging-1a2b3c4d", "E1A2B3C4D5E6F7")
    assert errores


def test_el_ejemplo_valido_de_permisos_pasa() -> None:
    assert errores_permisos(BASE_PERMISOS, "finanzas-web-staging-1a2b3c4d", "E1A2B3C4D5E6F7") == []


def recursos_de(documento: dict[str, Any]) -> list[str]:
    return [
        recurso
        for sentencia in documento.get("Statement", [])
        for recurso in como_lista(sentencia.get("Resource"))
    ]


def destino_de_staging() -> tuple[str, str]:
    """Bucket y distribución (o su marcador) que nombran los permisos de staging."""
    documento = leer_json("politicas/finanzas-github-staging/permisos.json")
    texto = json.dumps(documento)
    bucket = re.search(r"arn:aws:s3:::(finanzas-web-staging-[0-9a-f]{8})\"", texto)
    distribucion = re.search(r"distribution/(E[A-Z0-9]{8,20}|<ID_DISTRIBUCION_STAGING>)\"", texto)
    assert bucket, "ListBucket de staging debe apuntar a arn:aws:s3:::finanzas-web-staging-<8 hex>"
    assert distribucion, "los permisos de staging deben nombrar una distribución (o su marcador)"
    return bucket.group(1), distribucion.group(1)


def test_los_permisos_de_staging_reales() -> None:
    bucket, distribucion = destino_de_staging()
    documento = leer_json("politicas/finanzas-github-staging/permisos.json")
    errores = errores_permisos(documento, bucket, distribucion)
    assert not errores, "\n".join(errores)


def test_los_permisos_de_produccion_reales() -> None:
    documento = leer_json("politicas/finanzas-github-produccion/permisos.json")
    errores = errores_permisos(documento, BUCKET_PRODUCCION, DISTRIBUCION_PRODUCCION)
    assert not errores, "\n".join(errores)


# ---------------------------------------------------------------------------
# Aislamiento entre entornos y coincidencia con producción
# ---------------------------------------------------------------------------
def test_los_ids_de_produccion_del_test_coinciden_con_infra() -> None:
    politica = leer_json("politicas/finanzas-web-bucket/politica.json")
    sentencia = politica["Statement"][0]
    assert sentencia["Resource"] == arn_bucket(BUCKET_PRODUCCION) + "/*"
    condicion = sentencia["Condition"]["StringEquals"]["AWS:SourceArn"]
    assert condicion == arn_distribucion(DISTRIBUCION_PRODUCCION)
    distribucion = leer_json("cloudfront/distribucion.json")
    origen = distribucion["DistributionConfig"]["Origins"]["Items"][0]["DomainName"]
    assert origen == f"{BUCKET_PRODUCCION}.s3.eu-south-2.amazonaws.com"


def test_produccion_solo_nombra_su_bucket_y_su_distribucion() -> None:
    documento = leer_json("politicas/finanzas-github-produccion/permisos.json")
    permitidos = {
        arn_bucket(BUCKET_PRODUCCION),
        arn_bucket(BUCKET_PRODUCCION) + "/*",
        arn_distribucion(DISTRIBUCION_PRODUCCION),
    }
    ajenos = sorted(set(recursos_de(documento)) - permitidos)
    assert not ajenos, f"los permisos de producción nombran recursos que no son suyos: {ajenos}"
    assert "staging" not in json.dumps(documento).lower(), "producción nombra recursos de staging"


def test_staging_solo_nombra_su_bucket_y_su_distribucion() -> None:
    bucket, distribucion = destino_de_staging()
    documento = leer_json("politicas/finanzas-github-staging/permisos.json")
    permitidos = {arn_bucket(bucket), arn_bucket(bucket) + "/*", arn_distribucion(distribucion)}
    ajenos = sorted(set(recursos_de(documento)) - permitidos)
    assert not ajenos, f"los permisos de staging nombran recursos que no son suyos: {ajenos}"


@pytest.mark.parametrize(
    "archivo",
    [
        "politicas/finanzas-github-staging/permisos.json",
        "politicas/finanzas-github-staging/confianza.json",
        "politicas/finanzas-web-staging-bucket/politica.json",
        "cloudfront/distribucion-staging.json",
    ],
)
def test_staging_no_nombra_los_recursos_de_produccion(archivo: str) -> None:
    texto = json.dumps(leer_json(archivo))
    for recurso in (BUCKET_PRODUCCION, DISTRIBUCION_PRODUCCION):
        assert recurso not in texto, f"infra/{archivo} nombra el recurso de producción {recurso}"


# ---------------------------------------------------------------------------
# Política del bucket de staging
# ---------------------------------------------------------------------------
def errores_politica_bucket(documento: dict[str, Any], bucket: str, distribucion: str) -> list[str]:
    errores = []
    sentencias = documento.get("Statement")
    if not isinstance(sentencias, list) or not sentencias:
        return ["la política necesita sentencias"]
    for sentencia in sentencias:
        if sentencia.get("Effect") != "Allow":
            errores.append("la sentencia debe ser Allow")
        if sentencia.get("Principal") != {"Service": "cloudfront.amazonaws.com"}:
            errores.append("Principal debe ser solo cloudfront.amazonaws.com")
        if como_lista(sentencia.get("Action")) != ["s3:GetObject"]:
            errores.append("Action debe ser exactamente s3:GetObject")
        if como_lista(sentencia.get("Resource")) != [arn_bucket(bucket) + "/*"]:
            errores.append(f"Resource debe ser exactamente {arn_bucket(bucket)}/*")
        esperada = {"StringEquals": {"AWS:SourceArn": arn_distribucion(distribucion)}}
        if sentencia.get("Condition") != esperada:
            errores.append(f"Condition solo AWS:SourceArn = {arn_distribucion(distribucion)}")
    return errores


POLITICA_BASE = {
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "SoloLaDistribucionDeLaWebLee",
            "Effect": "Allow",
            "Principal": {"Service": "cloudfront.amazonaws.com"},
            "Action": "s3:GetObject",
            "Resource": arn_bucket("finanzas-web-staging-1a2b3c4d") + "/*",
            "Condition": {"StringEquals": {"AWS:SourceArn": arn_distribucion("E1A2B3C4D5E6F7")}},
        }
    ],
}

POLITICAS_INVALIDAS = [
    pytest.param(cambiar(POLITICA_BASE, 0, Action="s3:*"), id="s3:*"),
    pytest.param(
        cambiar(POLITICA_BASE, 0, Action=["s3:GetObject", "s3:PutObject"]), id="PutObject"
    ),
    pytest.param(cambiar(POLITICA_BASE, 0, Principal="*"), id="Principal *"),
    pytest.param(
        cambiar(POLITICA_BASE, 0, Principal={"AWS": f"arn:aws:iam::{CUENTA}:root"}),
        id="Principal de cuenta",
    ),
    pytest.param(
        cambiar(POLITICA_BASE, 0, Resource=arn_bucket("finanzas-web-staging-1a2b3c4d")),
        id="Resource sin /*",
    ),
    pytest.param(
        cambiar(POLITICA_BASE, 0, Resource=arn_bucket(BUCKET_PRODUCCION) + "/*"),
        id="Resource de otro bucket",
    ),
    pytest.param(
        cambiar(
            POLITICA_BASE,
            0,
            Condition={"StringEquals": {"AWS:SourceArn": arn_distribucion("E2A2B3C4D5E6F7")}},
        ),
        id="otra distribución",
    ),
    pytest.param(
        cambiar(
            POLITICA_BASE,
            0,
            Condition={"StringLike": {"AWS:SourceArn": arn_distribucion("*")}},
        ),
        id="SourceArn con comodín",
    ),
    pytest.param(cambiar(POLITICA_BASE, 0, Condition={}), id="sin condición"),
    pytest.param(cambiar(POLITICA_BASE, 0, Effect="Deny"), id="Effect Deny"),
]


@pytest.mark.parametrize("documento", POLITICAS_INVALIDAS)
def test_la_politica_del_bucket_rechaza_los_casos_limite(documento: dict[str, Any]) -> None:
    errores = errores_politica_bucket(documento, "finanzas-web-staging-1a2b3c4d", "E1A2B3C4D5E6F7")
    assert errores


def test_el_ejemplo_valido_de_la_politica_del_bucket_pasa() -> None:
    bucket = "finanzas-web-staging-1a2b3c4d"
    assert errores_politica_bucket(POLITICA_BASE, bucket, "E1A2B3C4D5E6F7") == []


def test_la_politica_del_bucket_de_staging_real() -> None:
    bucket, distribucion = destino_de_staging()
    documento = leer_json("politicas/finanzas-web-staging-bucket/politica.json")
    errores = errores_politica_bucket(documento, bucket, distribucion)
    assert not errores, "\n".join(errores)


# ---------------------------------------------------------------------------
# Distribución y OAC de staging
# ---------------------------------------------------------------------------
ETIQUETAS_STAGING = {
    "Proyecto": "finanzas-app",
    "Etapa": "v2-02",
    "Contexto": "web",
    "GestionadoPor": "cli",
}


def errores_distribucion(
    documento: dict[str, Any], bucket: str, produccion: dict[str, Any]
) -> list[str]:
    errores = []
    config = documento.get("DistributionConfig") or {}
    base = produccion["DistributionConfig"]
    origenes = (config.get("Origins") or {}).get("Items") or [{}]
    dominio = f"{bucket}.s3.eu-south-2.amazonaws.com"
    if len(origenes) != 1 or origenes[0].get("DomainName") != dominio:
        errores.append(f"el único origen debe ser {dominio}")
    comportamiento = config.get("DefaultCacheBehavior") or {}
    for clave in ("ResponseHeadersPolicyId", "CachePolicyId"):
        if comportamiento.get(clave) != base["DefaultCacheBehavior"][clave]:
            errores.append(f"{clave} debe ser el de producción")
    if config.get("PriceClass") != "PriceClass_100":
        errores.append("PriceClass debe ser PriceClass_100")
    if comportamiento.get("ViewerProtocolPolicy") != "redirect-to-https":
        errores.append("ViewerProtocolPolicy debe ser redirect-to-https")
    metodos = (comportamiento.get("AllowedMethods") or {}).get("Items")
    if sorted(metodos or []) != ["GET", "HEAD"]:
        errores.append(f"AllowedMethods debe ser solo GET y HEAD, no {metodos}")
    if (config.get("Logging") or {}).get("Enabled") is not False:
        errores.append("Logging.Enabled debe ser false")
    if config.get("CallerReference") in (None, base["CallerReference"]):
        errores.append("CallerReference debe existir y ser distinto del de producción")
    oac = origenes[0].get("OriginAccessControlId")
    if oac in (None, "", base["Origins"]["Items"][0]["OriginAccessControlId"]):
        errores.append("OriginAccessControlId debe existir y ser distinto del de producción")
    etiquetas = {e["Key"]: e["Value"] for e in (documento.get("Tags") or {}).get("Items", [])}
    if etiquetas != ETIQUETAS_STAGING:
        errores.append(f"las etiquetas deben ser exactamente {ETIQUETAS_STAGING}")
    return errores


def distribucion_base(produccion: dict[str, Any]) -> dict[str, Any]:
    copia = copy.deepcopy(produccion)
    config = copia["DistributionConfig"]
    config["CallerReference"] = "finanzas-web-staging-v2-02"
    config["Origins"]["Items"][0]["DomainName"] = (
        "finanzas-web-staging-1a2b3c4d.s3.eu-south-2.amazonaws.com"
    )
    config["Origins"]["Items"][0]["OriginAccessControlId"] = "<ID_OAC_STAGING>"
    copia["Tags"]["Items"] = [{"Key": k, "Value": v} for k, v in ETIQUETAS_STAGING.items()]
    return copia


def mutar_distribucion(base: dict[str, Any], ruta: list[str | int], valor: Any) -> dict[str, Any]:
    copia = copy.deepcopy(base)
    destino: Any = copia
    for paso in ruta[:-1]:
        destino = destino[paso]
    destino[ruta[-1]] = valor
    return copia


def casos_de_distribucion(base: dict[str, Any]) -> list[Any]:
    config = "DistributionConfig"
    comportamiento: list[str | int] = [config, "DefaultCacheBehavior"]
    origen: list[str | int] = [config, "Origins", "Items", 0]
    return [
        pytest.param(
            mutar_distribucion(
                base, [*origen, "DomainName"], "finanzas-web-79d2d087.s3.eu-south-2.amazonaws.com"
            ),
            id="origen en el bucket de producción",
        ),
        pytest.param(
            mutar_distribucion(
                base, [*origen, "DomainName"], "finanzas-web-staging-1a2b3c4d.s3.amazonaws.com"
            ),
            id="origen sin la región",
        ),
        pytest.param(
            mutar_distribucion(base, [*comportamiento, "CachePolicyId"], "otra-politica"),
            id="otra política de caché",
        ),
        pytest.param(
            mutar_distribucion(base, [*comportamiento, "ResponseHeadersPolicyId"], "otra"),
            id="otra política de cabeceras",
        ),
        pytest.param(
            mutar_distribucion(base, [config, "PriceClass"], "PriceClass_All"), id="PriceClass_All"
        ),
        pytest.param(
            mutar_distribucion(base, [*comportamiento, "ViewerProtocolPolicy"], "allow-all"),
            id="allow-all",
        ),
        pytest.param(
            mutar_distribucion(
                base,
                [*comportamiento, "AllowedMethods", "Items"],
                ["GET", "HEAD", "POST", "PUT", "PATCH", "OPTIONS", "DELETE"],
            ),
            id="todos los métodos",
        ),
        pytest.param(
            mutar_distribucion(base, [config, "Logging", "Enabled"], True), id="logs activados"
        ),
        pytest.param(
            mutar_distribucion(base, [config, "CallerReference"], "finanzas-web-etapa-4"),
            id="mismo CallerReference que producción",
        ),
        pytest.param(
            mutar_distribucion(base, [*origen, "OriginAccessControlId"], "EK6DOQ3WRDS51"),
            id="mismo OAC que producción",
        ),
        pytest.param(
            mutar_distribucion(base, ["Tags", "Items"], [{"Key": "Proyecto", "Value": "x"}]),
            id="faltan etiquetas",
        ),
        pytest.param(
            mutar_distribucion(base, ["Tags", "Items"], etiquetas_con_etapa("4")),
            id="Etapa distinta de v2-02",
        ),
    ]


def etiquetas_con_etapa(etapa: str) -> list[dict[str, str]]:
    etiquetas = {**ETIQUETAS_STAGING, "Etapa": etapa}
    return [{"Key": clave, "Value": valor} for clave, valor in etiquetas.items()]


PRODUCCION_DISTRIBUCION = json.loads((INFRA / "cloudfront/distribucion.json").read_text())


CASOS_DE_DISTRIBUCION = casos_de_distribucion(distribucion_base(PRODUCCION_DISTRIBUCION))


@pytest.mark.parametrize("documento", CASOS_DE_DISTRIBUCION)
def test_la_distribucion_rechaza_los_casos_limite(documento: dict[str, Any]) -> None:
    errores = errores_distribucion(
        documento, "finanzas-web-staging-1a2b3c4d", PRODUCCION_DISTRIBUCION
    )
    assert errores


def test_el_ejemplo_valido_de_distribucion_pasa() -> None:
    base = distribucion_base(PRODUCCION_DISTRIBUCION)
    errores = errores_distribucion(base, "finanzas-web-staging-1a2b3c4d", PRODUCCION_DISTRIBUCION)
    assert errores == []


def test_la_distribucion_de_staging_real() -> None:
    bucket, _ = destino_de_staging()
    documento = leer_json("cloudfront/distribucion-staging.json")
    errores = errores_distribucion(documento, bucket, PRODUCCION_DISTRIBUCION)
    assert not errores, "\n".join(errores)


def test_el_oac_de_staging() -> None:
    oac = leer_json("cloudfront/oac-staging.json")
    assert oac.get("Name") == "finanzas-web-staging-oac"
    assert oac.get("SigningProtocol") == "sigv4"
    assert oac.get("SigningBehavior") == "always"
    assert oac.get("OriginAccessControlOriginType") == "s3"


# ---------------------------------------------------------------------------
# Archivos de infra/ en general
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("ruta", ARCHIVOS_NUEVOS)
def test_existen_los_json_nuevos_de_la_mejora(ruta: str) -> None:
    leer_json(ruta)


def test_todos_los_json_de_infra_se_pueden_leer() -> None:
    rotos = []
    for archivo in sorted(INFRA.rglob("*.json")):
        try:
            json.loads(archivo.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            rotos.append(f"{archivo.relative_to(RAIZ)}: {error}")
    assert not rotos, "JSON roto:\n" + "\n".join(rotos)


def test_sin_marcadores() -> None:
    """En rojo hasta el paso 4: el hilo principal sustituye los marcadores al crear los recursos."""
    for ruta in ARCHIVOS_NUEVOS:
        leer_json(ruta)  # sin los archivos nuevos no hay nada que comprobar
    encontrados = []
    for archivo in sorted(INFRA.rglob("*")):
        if not archivo.is_file():
            continue
        texto = archivo.read_text(encoding="utf-8", errors="ignore")
        encontrados += [f"{archivo.relative_to(RAIZ)}: {m}" for m in MARCADORES if m in texto]
    assert not encontrados, "quedan marcadores por sustituir:\n" + "\n".join(encontrados)
