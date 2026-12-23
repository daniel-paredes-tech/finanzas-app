"""Fitness functions de la mejora 05 (plan, sección 11; ADR 0035 y 0036): FF-12 (upcasters), FF-22
(CSP), FF-27 (S3 por contexto), FF-28 (el archivo sin campos internos), FF-29 (el borrado vacía
cada bucket de personas) y FF-30 (traductores y filtro del publicador).

Cada comprobador tiene su test con un ejemplo malo sintético (si no, un comprobador roto daría
siempre verde). Los tests contra el repositorio real fallan hoy donde falta lo que el plan crea
(los 7 roles, el bucket, el traductor, la CSP) y pasan donde ya está todo (el esquema del archivo).
La prueba de mutación de cada una (estropear el dato real y ver que falla) la hace el hilo
principal y la anota en el plan (sección 17).
"""

import ast
import json
import re
from typing import Any

import pytest

from tests.arquitectura.analisis import BACKEND, CONTRATOS, INFRA, PLATAFORMA, RAIZ, leer_json
from tests.arquitectura.test_infra_web import directivas
from tests.arquitectura.test_versionado_de_datos import tipos_de_las_cadenas

Documento = dict[str, Any]

CONTEXTOS_CON_PARTE = ("transacciones", "plantillas", "presupuestos", "recurrentes")
ROLES_DE_CONTEXTO = tuple(f"finanzas-{c}-portabilidad" for c in CONTEXTOS_CON_PARTE)
ROLES_DE_PORTABILIDAD = (
    "finanzas-portabilidad-api",
    "finanzas-portabilidad-archivos",
    "finanzas-portabilidad-eventos",
)
LOS_SIETE_ROLES = (*ROLES_DE_PORTABILIDAD, *ROLES_DE_CONTEXTO)
TIPOS_DE_PORTABILIDAD = {
    "Exportacion",
    "ImportacionCompleta",
    "SolicitudTransaccionPortabilidad",
}


# --- FF-27: S3 por contexto -------------------------------------------------------------------


def _como_lista(valor: Any) -> list[str]:
    if valor is None:
        return []
    return [valor] if isinstance(valor, str) else list(valor)


def _sentencias_de_s3(politica: Documento) -> list[tuple[list[str], list[str]]]:
    """(acciones de S3, recursos) de cada sentencia Allow que toque S3."""
    resultado = []
    for sentencia in _como_lista_de_sentencias(politica):
        acciones = [a for a in _como_lista(sentencia.get("Action")) if a.startswith("s3:")]
        if sentencia.get("Effect") == "Allow" and acciones:
            resultado.append((acciones, _como_lista(sentencia.get("Resource"))))
    return resultado


def _como_lista_de_sentencias(politica: Documento) -> list[Documento]:
    sentencias = politica.get("Statement", [])
    return [sentencias] if isinstance(sentencias, dict) else list(sentencias)


def _es_del_bucket_de_portabilidad(recurso: str) -> bool:
    return recurso.startswith("arn:aws:s3:::finanzas-portabilidad-")


def problemas_de_s3_por_contexto(roles: dict[str, Documento]) -> list[str]:
    """FF-27: el rol de cada contexto solo nombra objetos de su contexto, y solo los roles de
    portabilidad pueden listar el bucket o leer el ZIP y la subida."""
    problemas: list[str] = []
    for rol, politica in sorted(roles.items()):
        propios = [c for c in CONTEXTOS_CON_PARTE if rol == f"finanzas-{c}-portabilidad"]
        contexto = propios[0] if propios else None
        for acciones, recursos in _sentencias_de_s3(politica):
            del_bucket = [r for r in recursos if _es_del_bucket_de_portabilidad(r)]
            if contexto is not None:
                permitidos = tuple(
                    f"/{contexto}.{tipo}.json" for tipo in ("parte", "import", "resultado")
                )
                problemas += [
                    f"{rol}: {r} no es un objeto de su contexto ({contexto})"
                    for r in del_bucket
                    if not r.endswith(permitidos)
                ]
                continue
            if rol in ROLES_DE_PORTABILIDAD:
                continue
            for recurso in del_bucket:
                if "s3:ListBucket" in acciones or "s3:*" in acciones:
                    problemas.append(f"{rol}: {recurso} con s3:ListBucket")
                if any(a in acciones for a in ("s3:GetObject", "s3:*")) and (
                    recurso.endswith(("mis-datos-finanzas.zip", "archivo.subida.zip", "/*"))
                    or "*" in recurso.rsplit("/", 1)[-1]
                ):
                    problemas.append(f"{rol}: {recurso} con s3:GetObject")
    return problemas


def _politicas_reales() -> dict[str, Documento]:
    carpetas = sorted((INFRA / "politicas").iterdir())
    return {
        c.name: leer_json(c / "permisos.json") for c in carpetas if (c / "permisos.json").exists()
    }


def test_existen_los_permisos_de_los_siete_roles_nuevos() -> None:
    """Plan 9.1 y 13.1: cada rol con su `confianza.json` y su `permisos.json`."""
    faltan = [
        f"infra/politicas/{rol}/{archivo}"
        for rol in LOS_SIETE_ROLES
        for archivo in ("confianza.json", "permisos.json")
        if not (INFRA / "politicas" / rol / archivo).exists()
    ]

    assert not faltan, "\n".join(faltan)


def test_ff27_los_roles_reales_respetan_s3_por_contexto() -> None:
    politicas = _politicas_reales()
    assert len(politicas) > 10  # se han leído las políticas existentes

    assert problemas_de_s3_por_contexto(politicas) == []


def test_ff27_cada_rol_de_contexto_solo_escribe_su_parte_y_su_resultado() -> None:
    """Más fuerte que el comprobador genérico: los permisos reales de los cuatro roles de
    contexto nombran su `.parte.json`, su `.import.json` o su `.resultado.json` y nada más."""
    for rol in ROLES_DE_CONTEXTO:
        politica = leer_json(INFRA / "politicas" / rol / "permisos.json")
        contexto = rol.removeprefix("finanzas-").removesuffix("-portabilidad")
        recursos = [
            r
            for _, recursos in _sentencias_de_s3(politica)
            for r in recursos
            if _es_del_bucket_de_portabilidad(r)
        ]
        assert recursos, rol
        for recurso in recursos:
            assert re.search(rf"/{contexto}\.(parte|import|resultado)\.json$", recurso), recurso


def _rol(acciones: list[str], recurso: str) -> Documento:
    sentencia = {"Effect": "Allow", "Action": acciones, "Resource": recurso}
    return {"Statement": [sentencia]}


BUCKET = "arn:aws:s3:::finanzas-portabilidad-abc123"


def test_ff27_el_comprobador_admite_lo_bueno() -> None:
    buenos = {
        "finanzas-plantillas-portabilidad": _rol(
            ["s3:PutObject"], f"{BUCKET}/*/exportaciones/*/plantillas.parte.json"
        ),
        "finanzas-portabilidad-archivos": _rol(["s3:ListBucket"], BUCKET),
        "finanzas-importacion-api": _rol(["s3:PutObject"], "arn:aws:s3:::finanzas-otro-x/*"),
    }

    assert problemas_de_s3_por_contexto(buenos) == []


@pytest.mark.parametrize(
    ("rol", "politica"),
    [
        (
            "finanzas-plantillas-portabilidad",
            _rol(["s3:PutObject"], f"{BUCKET}/*/exportaciones/*/recurrentes.parte.json"),
        ),
        ("finanzas-plantillas-portabilidad", _rol(["s3:PutObject"], f"{BUCKET}/*")),
        ("finanzas-presupuestos-portabilidad", _rol(["s3:GetObject"], f"{BUCKET}/*/*.import.json")),
        (
            "finanzas-recurrentes-portabilidad",
            _rol(["s3:GetObject"], f"{BUCKET}/*/importaciones/*/transacciones.import.json"),
        ),
        ("finanzas-transacciones-api", _rol(["s3:ListBucket"], BUCKET)),
        ("finanzas-tickets-api", _rol(["s3:GetObject"], f"{BUCKET}/a/mis-datos-finanzas.zip")),
        ("finanzas-otra", _rol(["s3:GetObject"], f"{BUCKET}/a/archivo.subida.zip")),
        ("finanzas-otra", _rol(["s3:*"], f"{BUCKET}/*")),
    ],
)
def test_ff27_el_comprobador_detecta_cada_ejemplo_malo(rol: str, politica: Documento) -> None:
    assert problemas_de_s3_por_contexto({rol: politica}), rol


# --- FF-28: el archivo sin campos internos ----------------------------------------------------

PROHIBIDAS = frozenset(
    {
        "PK",
        "SK",
        "GSI1PK",
        "GSI1SK",
        "sub",
        "usuarioId",
        "schemaVersion",
        "version",
        "correlationId",
        "expiraEn",
        "creadoEn",
        "actualizadoEn",
    }
)


def problemas_del_archivo(esquema: Any, ruta: str = "#") -> list[str]:
    """FF-28: todo objeto del esquema está cerrado y ninguna propiedad es interna."""
    problemas: list[str] = []
    if isinstance(esquema, dict):
        propiedades = esquema.get("properties")
        if esquema.get("type") == "object" and esquema.get("additionalProperties") is not False:
            problemas.append(f"{ruta}: objeto sin additionalProperties: false")
        if isinstance(propiedades, dict):
            for nombre in sorted(PROHIBIDAS & set(propiedades)):
                problemas.append(f"{ruta}: propiedad interna {nombre!r}")
        for clave, valor in esquema.items():
            problemas += problemas_del_archivo(valor, f"{ruta}/{clave}")
    elif isinstance(esquema, list):
        for posicion, elemento in enumerate(esquema):
            problemas += problemas_del_archivo(elemento, f"{ruta}/{posicion}")
    return problemas


def test_ff28_el_esquema_real_del_archivo_esta_cerrado_y_sin_campos_internos() -> None:
    esquema = leer_json(CONTRATOS / "portabilidad" / "archivo.v1.json")

    assert len(esquema["$defs"]) >= 10  # se ha leído el esquema entero
    assert problemas_del_archivo(esquema) == []


def test_ff28_el_comprobador_detecta_un_objeto_abierto() -> None:
    abierto = {"type": "object", "properties": {"a": {"type": "string"}}}

    assert problemas_del_archivo({"$defs": {"X": abierto}}) == [
        "#/$defs/X: objeto sin additionalProperties: false"
    ]


@pytest.mark.parametrize("campo", sorted(PROHIBIDAS))
def test_ff28_el_comprobador_detecta_cada_propiedad_interna(campo: str) -> None:
    cerrado = {
        "type": "object",
        "additionalProperties": False,
        "properties": {campo: {"type": "string"}},
    }

    problemas = problemas_del_archivo({"properties": {"x": cerrado}})

    assert problemas == [f"#/properties/x: propiedad interna {campo!r}"]


def test_ff28_el_comprobador_mira_dentro_de_listas_y_condiciones() -> None:
    anidado = {"allOf": [{"then": {"items": {"type": "object", "properties": {"sub": {}}}}}]}

    assert len(problemas_del_archivo(anidado)) == 2


# --- FF-29: el borrado vacía cada bucket de personas ------------------------------------------

# Buckets sin claves `<sub>/`: la web y el estado de Terraform (ADR 0038).
BUCKETS_SIN_DATOS_DE_PERSONAS = frozenset({"web", "frontend", "web-staging", "terraform-estado"})


def problemas_de_borrado(carpetas: list[str], script: str) -> list[str]:
    """FF-29: cada carpeta de `infra/s3/` que guarda claves `<sub>/` (todas salvo
    `BUCKETS_SIN_DATOS_DE_PERSONAS`) tiene su variable `BUCKET_<NOMBRE>` en
    `scripts/borrar-usuario.sh`."""
    problemas = []
    for nombre in sorted(carpetas):
        variable = f"BUCKET_{nombre.upper().replace('-', '_')}"
        if nombre not in BUCKETS_SIN_DATOS_DE_PERSONAS and variable not in script:
            problemas.append(
                f"infra/s3/{nombre}: el bucket no aparece en scripts/borrar-usuario.sh "
                f"(falta {variable})"
            )
    return problemas


def _carpetas_de_s3() -> list[str]:
    return [c.name for c in (INFRA / "s3").iterdir() if c.is_dir()]


def test_ff29_el_script_de_borrado_cubre_cada_bucket_de_infra() -> None:
    script = (RAIZ / "scripts" / "borrar-usuario.sh").read_text(encoding="utf-8")
    carpetas = _carpetas_de_s3()
    assert {"importaciones", "tickets"} <= set(carpetas)

    assert problemas_de_borrado(carpetas, script) == []


def test_el_bucket_de_portabilidad_existe_en_infra_y_el_borrado_lo_vacia() -> None:
    """Enmienda del ADR 0027: `borrar-usuario.sh` vacía también `<sub>/` del bucket nuevo."""
    for archivo in ("politica", "ciclo-de-vida", "cors", "notificacion"):
        assert (INFRA / "s3" / "portabilidad" / f"{archivo}.json").exists(), archivo
    script = (RAIZ / "scripts" / "borrar-usuario.sh").read_text(encoding="utf-8")
    assert "BUCKET_PORTABILIDAD" in script


def test_ff29_el_comprobador_detecta_un_bucket_sin_borrado() -> None:
    script = 'export BUCKET_IMPORTACIONES="x"\n'

    assert problemas_de_borrado(["importaciones", "portabilidad"], script) == [
        "infra/s3/portabilidad: el bucket no aparece en scripts/borrar-usuario.sh "
        "(falta BUCKET_PORTABILIDAD)"
    ]


def test_ff29_el_comprobador_ignora_los_buckets_de_la_web() -> None:
    assert problemas_de_borrado(["web", "web-staging"], "") == []


# --- FF-30: traductores y filtro del publicador -----------------------------------------------


def tipos_de_los_traductores(codigo: str) -> set[str]:
    """Las claves de `TRADUCTORES = {...}` en `dependencias.py`."""
    for nodo in ast.walk(ast.parse(codigo)):
        objetivos: list[Any] = []
        if isinstance(nodo, ast.AnnAssign):
            objetivos = [nodo.target]
        elif isinstance(nodo, ast.Assign):
            objetivos = list(nodo.targets)
        valor = getattr(nodo, "value", None)
        if any(getattr(t, "id", "") == "TRADUCTORES" for t in objetivos) and isinstance(
            valor, ast.Dict
        ):
            return {str(k.value) for k in valor.keys if isinstance(k, ast.Constant)}
    return set()


def tipos_del_filtro(filtro: Documento) -> set[str]:
    tipos: set[str] = set()
    for item in filtro.get("Filters", []):
        patron = json.loads(item["Pattern"])
        dynamodb = patron.get("dynamodb", {})
        for imagen in ("NewImage", "OldImage"):
            tipos |= set(dynamodb.get(imagen, {}).get("tipoEntidad", {}).get("S", []))
    return tipos


def problemas_de_filtro(traductores: set[str], filtro: set[str]) -> list[str]:
    return [
        f"{t}: tiene traductor y no aparece en el filtro del mapeo de Streams"
        for t in sorted(traductores - filtro)
    ] + [
        f"{t}: aparece en el filtro y no tiene traductor en dependencias.py"
        for t in sorted(filtro - traductores)
    ]


RUTA_DEPENDENCIAS = PLATAFORMA / "publicador" / "entrada" / "dependencias.py"
RUTA_FILTRO = INFRA / "eventos" / "filtro-publicador.json"


def test_ff30_cada_traductor_esta_en_el_filtro_y_al_reves() -> None:
    traductores = tipos_de_los_traductores(RUTA_DEPENDENCIAS.read_text(encoding="utf-8"))
    filtro = tipos_del_filtro(leer_json(RUTA_FILTRO))
    assert len(traductores) >= 4 and len(filtro) >= 4

    assert problemas_de_filtro(traductores, filtro) == []


def test_el_publicador_conoce_los_tres_tipos_de_portabilidad() -> None:
    traductores = tipos_de_los_traductores(RUTA_DEPENDENCIAS.read_text(encoding="utf-8"))
    filtro = tipos_del_filtro(leer_json(RUTA_FILTRO))

    assert traductores >= TIPOS_DE_PORTABILIDAD
    assert filtro >= TIPOS_DE_PORTABILIDAD


def test_el_filtro_de_portabilidad_solo_deja_pasar_lo_que_publica() -> None:
    """Plan 10: un patrón de INSERT (exportación y solicitud) y otro de MODIFY a CONFIRMADA,
    sin pasar de 5 patrones (el máximo del mapeo)."""
    patrones = [json.loads(p["Pattern"]) for p in leer_json(RUTA_FILTRO)["Filters"]]
    assert len(patrones) <= 5

    inserts = [p for p in patrones if p.get("eventName") == ["INSERT"]]
    modifys = [p for p in patrones if p.get("eventName") == ["MODIFY"]]
    tipos_insert = {t for p in inserts for t in p["dynamodb"]["NewImage"]["tipoEntidad"]["S"]}
    assert {"Exportacion", "SolicitudTransaccionPortabilidad"} <= tipos_insert
    assert any(
        p["dynamodb"]["NewImage"]["tipoEntidad"]["S"] == ["ImportacionCompleta"]
        and p["dynamodb"]["NewImage"]["estado"]["S"] == ["CONFIRMADA"]
        for p in modifys
    )


def test_ff30_el_comprobador_detecta_los_dos_sentidos() -> None:
    assert problemas_de_filtro({"A", "B"}, {"A"}) == [
        "B: tiene traductor y no aparece en el filtro del mapeo de Streams"
    ]
    assert problemas_de_filtro({"A"}, {"A", "C"}) == [
        "C: aparece en el filtro y no tiene traductor en dependencias.py"
    ]
    assert problemas_de_filtro({"A"}, {"A"}) == []


def test_ff30_el_lector_de_traductores_y_del_filtro() -> None:
    codigo = 'TRADUCTORES: Mapping[str, Traductor] = {"A": f, "B": g}\n'
    filtro = {"Filters": [{"Pattern": '{"dynamodb":{"NewImage":{"tipoEntidad":{"S":["A","B"]}}}}'}]}

    assert tipos_de_los_traductores(codigo) == {"A", "B"}
    assert tipos_del_filtro(filtro) == {"A", "B"}


# --- FF-12: las cadenas de upcasters de portabilidad ------------------------------------------


def test_ff12_los_tres_tipos_de_portabilidad_tienen_su_cadena_de_upcasters() -> None:
    carpeta = BACKEND / "contextos" / "portabilidad" / "infraestructura"
    assert carpeta.is_dir(), "falta contextos/portabilidad/infraestructura/"
    tipos: set[str] = set()
    for archivo in sorted(carpeta.glob("*.py")):
        tipos |= set(tipos_de_las_cadenas(archivo.read_text(encoding="utf-8")))

    assert tipos >= TIPOS_DE_PORTABILIDAD


def test_ff12_el_cupo_de_portabilidad_sin_tipo_entidad_no_necesita_excepcion() -> None:
    """`PORTCUPO#` es un contador con TTL como `IMPORTCUPO#`. Si el implementador escribe
    `tipoEntidad` en él, debe añadir su expresión exacta a `EXCEPCIONES_DE_VERSION` de
    test_versionado_de_datos.py (ADR 0035, punto 7); lo más simple es no escribirlo."""
    carpeta = BACKEND / "contextos" / "portabilidad" / "infraestructura"
    assert carpeta.is_dir(), "falta contextos/portabilidad/infraestructura/"
    codigo = "\n".join(a.read_text(encoding="utf-8") for a in sorted(carpeta.glob("*.py")))
    assert "PORTCUPO#" in codigo


# --- FF-22: la CSP con el bucket nuevo --------------------------------------------------------


def test_ff22_connect_src_incluye_el_origen_concreto_del_bucket_de_portabilidad() -> None:
    """La subida del ZIP es un `fetch` desde la web: necesita su origen en `connect-src`. Añadir un
    origen concreto no relaja la CSP (`*` o `https:` sí)."""
    politica = leer_json(INFRA / "cloudfront" / "cabeceras-seguridad.json")
    csp = politica["SecurityHeadersConfig"]["ContentSecurityPolicy"]["ContentSecurityPolicy"]
    origenes = directivas(csp)["connect-src"]

    portabilidad = [o for o in origenes if o.startswith("https://finanzas-portabilidad-")]
    assert len(portabilidad) == 1
    assert portabilidad[0].endswith(".s3.eu-south-2.amazonaws.com")
    assert "*" not in "".join(origenes) and "https:" not in origenes
