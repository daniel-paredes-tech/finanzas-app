"""Fitness functions de IAM en `infra/politicas/` (ADR 0035): FF-14, FF-15, FF-16 y FF-17.

- FF-14: mínimo privilegio, sin comodines injustificados (CLAUDE.md 4, "Seguridad").
- FF-15: confianzas correctas. El fallo de la etapa 9 (recurrentes sin generar del 09/12 al
  13/12) pasó Access Analyzer: el Scheduler debe fijar el ARN del GRUPO, no el de la programación.
- FF-16: todo rol de Lambda está en el corte de Budgets (ADR 0019).
- FF-17: prefijos de idempotencia únicos y alineados con su `LeadingKeys` (estado.md, "Pendiente").
"""

import ast
from pathlib import Path
from typing import Any

from tests.arquitectura.analisis import (
    CONTEXTOS,
    INFRA,
    leer_json,
    problemas_de_excepciones,
)

POLITICAS = INFRA / "politicas"
Documento = dict[str, Any]

SUFIJO_SIN_RECURSO = "NoAdmiteRestringirPorRecurso"
SIN_RECURSO = {"xray:PutTraceSegments", "xray:PutTelemetryRecords", "dynamodb:ListStreams"}

# Roles cuya política admite algo que la regla general rechaza, con su motivo.
EXCEPCIONES_IAM: dict[str, str] = {}


def _lista(valor: Any) -> list[Any]:
    if valor is None:
        return []
    return valor if isinstance(valor, list) else [valor]


def roles_con_permisos() -> list[Path]:
    return sorted(POLITICAS.glob("*/permisos.json"))


def roles_con_confianza() -> list[Path]:
    return sorted(POLITICAS.glob("*/confianza.json"))


# --- FF-14 ---------------------------------------------------------------------------------


def problemas_de_comodines(nombre: str, permisos: Documento) -> list[str]:
    problemas = []
    for sentencia in _lista(permisos.get("Statement")):
        if sentencia.get("Effect") != "Allow":
            continue  # un Deny puede usar `*` (el corte de emergencia)
        sid = sentencia.get("Sid", "<sin Sid>")
        acciones = [str(a) for a in _lista(sentencia.get("Action"))]
        if "NotAction" in sentencia:
            problemas.append(f"{nombre}/{sid}: un Allow con NotAction")
        for accion in acciones:
            if accion == "*" or accion.endswith(":*"):
                problemas.append(f"{nombre}/{sid}: la acción {accion} es un comodín")
        if "NotResource" in sentencia:
            problemas.append(f"{nombre}/{sid}: un Allow con NotResource")
        if "*" in [str(r) for r in _lista(sentencia.get("Resource"))]:
            if not sid.endswith(SUFIJO_SIN_RECURSO):
                problemas.append(f"{nombre}/{sid}: Resource * sin el sufijo {SUFIJO_SIN_RECURSO}")
            fuera = sorted(set(acciones) - SIN_RECURSO)
            if fuera:
                problemas.append(f"{nombre}/{sid}: Resource * con acciones con ARN: {fuera}")
    return problemas


def test_ninguna_politica_da_comodines_sin_justificar() -> None:
    """FF-14 (CLAUDE.md 4): sin `Action: *` ni `servicio:*` y `Resource: *` solo donde el servicio
    no admite otra cosa (X-Ray y `ListStreams`), con el sufijo en el `Sid`."""
    archivos = roles_con_permisos()
    assert len(archivos) >= 28
    problemas = []
    for archivo in archivos:
        nombre = archivo.parent.name
        if nombre in EXCEPCIONES_IAM:
            continue
        problemas += problemas_de_comodines(nombre, leer_json(archivo))

    assert not problemas, "\n".join(problemas)


def test_las_excepciones_de_iam_citan_su_fuente() -> None:
    assert problemas_de_excepciones(EXCEPCIONES_IAM, existe=lambda _: True) == []


def _permisos(*sentencias: Documento) -> Documento:
    return {"Version": "2012-10-17", "Statement": list(sentencias)}


def _allow(accion: Any, recurso: Any = "arn:x", sid: str = "Algo") -> Documento:
    return {"Sid": sid, "Effect": "Allow", "Action": accion, "Resource": recurso}


def test_el_comprobador_de_comodines_detecta_los_casos_malos() -> None:
    casos = {
        "servicio:*": _allow("s3:*"),
        "todo": _allow("*"),
        "todo en lista": _allow(["dynamodb:GetItem", "*"]),
        "recurso * sin sufijo": _allow("xray:PutTraceSegments", "*", "XRay"),
        "recurso * con una acción que admite ARN": _allow(
            "dynamodb:GetItem", "*", "XNoAdmiteRestringirPorRecurso"
        ),
        "recurso * en lista": _allow("xray:PutTraceSegments", ["*"], "Algo"),
        "NotAction": {"Sid": "Algo", "Effect": "Allow", "NotAction": "iam:*", "Resource": "x"},
    }

    for caso, sentencia in casos.items():
        assert problemas_de_comodines("rol", _permisos(sentencia)), caso


def test_el_comprobador_de_comodines_admite_lo_justificado_y_los_deny() -> None:
    admitidas = _permisos(
        _allow(
            ["xray:PutTraceSegments", "xray:PutTelemetryRecords"],
            "*",
            "XRayNoAdmiteRestringirPorRecurso",
        ),
        _allow("dynamodb:ListStreams", "*", "ListarStreamsNoAdmiteRestringirPorRecurso"),
        _allow("dynamodb:GetItem"),
        {"Sid": "Corte", "Effect": "Deny", "Action": ["dynamodb:*", "*"], "Resource": "*"},
    )

    assert problemas_de_comodines("rol", admitidas) == []


# --- FF-15 ---------------------------------------------------------------------------------


def servicios_de_confianza(confianza: Documento) -> set[str]:
    servicios: set[str] = set()
    for sentencia in _lista(confianza.get("Statement")):
        principal = sentencia.get("Principal", {})
        if isinstance(principal, dict):
            servicios |= {str(s) for s in _lista(principal.get("Service"))}
    return servicios


def _condiciones(sentencia: Documento, clave: str) -> list[str]:
    valores: list[str] = []
    for operador in sentencia.get("Condition", {}).values():
        valores += [str(v) for v in _lista(operador.get(clave))]
    return valores


def problemas_de_confianza(nombre: str, confianza: Documento) -> list[str]:
    servicios = servicios_de_confianza(confianza)
    problemas = []
    if "lambda.amazonaws.com" in servicios and servicios != {"lambda.amazonaws.com"}:
        otros = sorted(servicios - {"lambda.amazonaws.com"})
        problemas.append(f"{nombre}: un rol de Lambda confía también en {otros}")
    if "scheduler.amazonaws.com" in servicios:
        for sentencia in _lista(confianza.get("Statement")):
            origenes = _condiciones(sentencia, "aws:SourceArn")
            if not origenes or not all(
                o.endswith(":schedule-group/finanzas-app") and "*" not in o for o in origenes
            ):
                problemas.append(
                    f"{nombre}: el aws:SourceArn del Scheduler debe ser el ARN del GRUPO "
                    f"schedule-group/finanzas-app, sin comodines (tiene {origenes})"
                )
            cuentas = _condiciones(sentencia, "aws:SourceAccount")
            if not cuentas or not all(c.isdigit() and len(c) == 12 for c in cuentas):
                problemas.append(f"{nombre}: falta aws:SourceAccount con la cuenta (12 cifras)")
    return problemas


def test_las_confianzas_son_las_correctas() -> None:
    """FF-15: los roles de Lambda solo confían en lambda.amazonaws.com; los del Scheduler fijan
    el ARN del grupo `finanzas-app` y la cuenta (el fallo de la etapa 9)."""
    archivos = roles_con_confianza()
    assert len(archivos) >= 27
    problemas = []
    for archivo in archivos:
        problemas += problemas_de_confianza(archivo.parent.name, leer_json(archivo))

    assert not problemas, "\n".join(problemas)


def _scheduler(arn: str, cuenta: str | None = "123456789012") -> Documento:
    condicion: Documento = {"ArnEquals": {"aws:SourceArn": arn}}
    if cuenta is not None:
        condicion["StringEquals"] = {"aws:SourceAccount": cuenta}
    return {
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "scheduler.amazonaws.com"},
                "Action": "sts:AssumeRole",
                "Condition": condicion,
            }
        ]
    }


GRUPO = "arn:aws:scheduler:eu-south-2:123456789012:schedule-group/finanzas-app"


def test_el_comprobador_de_confianza_detecta_el_arn_de_la_programacion() -> None:
    assert problemas_de_confianza("s", _scheduler(GRUPO.replace("-group", "")))
    de_programacion = GRUPO.replace("schedule-group", "schedule") + "/x"
    assert problemas_de_confianza("s", _scheduler(de_programacion))
    assert problemas_de_confianza("s", _scheduler(GRUPO + "/*"))
    assert problemas_de_confianza("s", _scheduler(GRUPO.replace("finanzas-app", "*")))


def test_el_comprobador_de_confianza_exige_la_cuenta() -> None:
    assert problemas_de_confianza("s", _scheduler(GRUPO, cuenta=None))
    assert problemas_de_confianza("s", _scheduler(GRUPO, cuenta="cuenta"))


def test_el_comprobador_de_confianza_admite_el_arn_del_grupo() -> None:
    assert problemas_de_confianza("s", _scheduler(GRUPO)) == []


def test_el_comprobador_de_confianza_detecta_un_rol_de_lambda_con_otro_servicio() -> None:
    mixto = {
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": ["lambda.amazonaws.com", "ec2.amazonaws.com"]},
                "Action": "sts:AssumeRole",
            }
        ]
    }
    solo_lambda = {
        "Statement": [
            {
                "Effect": "Allow",
                "Principal": {"Service": "lambda.amazonaws.com"},
                "Action": "sts:AssumeRole",
            }
        ]
    }

    assert problemas_de_confianza("l", mixto)
    assert problemas_de_confianza("l", solo_lambda) == []


# --- FF-16 ---------------------------------------------------------------------------------


def roles_de_lambda() -> set[str]:
    return {
        archivo.parent.name
        for archivo in roles_con_confianza()
        if servicios_de_confianza(leer_json(archivo)) == {"lambda.amazonaws.com"}
    }


def roles_del_corte(permisos: Documento) -> set[str]:
    """Los nombres de rol (sin cuenta) de los `Resource` de la acción de Budgets."""
    return {
        str(recurso).rsplit("role/", 1)[-1]
        for sentencia in _lista(permisos.get("Statement"))
        for recurso in _lista(sentencia.get("Resource"))
    }


def roles_sin_corte(lambdas: set[str], corte: set[str]) -> list[str]:
    return sorted(lambdas - corte)


def test_todos_los_roles_de_lambda_estan_en_el_corte_de_budgets() -> None:
    """FF-16 (ADR 0019): cada rol de Lambda nuevo se añade a la acción de Budgets; si no, esa
    Lambda quedaría fuera del corte de emergencia."""
    lambdas = roles_de_lambda()
    corte = roles_del_corte(leer_json(POLITICAS / "finanzas-budgets-accion" / "permisos.json"))

    assert len(lambdas) >= 22
    assert roles_sin_corte(lambdas, corte) == []


def test_el_comprobador_del_corte_detecta_un_rol_que_falta() -> None:
    assert roles_sin_corte({"finanzas-a", "finanzas-b"}, {"finanzas-a"}) == ["finanzas-b"]


def test_el_comprobador_del_corte_compara_por_nombre_sin_la_cuenta() -> None:
    permisos = _permisos(
        {"Effect": "Allow", "Resource": ["arn:aws:iam::111111111111:role/finanzas-a"]}
    )

    assert roles_del_corte(permisos) == {"finanzas-a"}


def test_el_corte_no_exige_roles_que_no_son_de_lambda() -> None:
    lambdas = roles_de_lambda()

    assert "finanzas-scheduler-recurrentes" not in lambdas
    assert "finanzas-budgets-accion" not in lambdas
    assert "finanzas-github-produccion" not in lambdas


# --- FF-17 ---------------------------------------------------------------------------------


def prefijos_de_idempotencia(codigo: str) -> list[str]:
    return [
        str(nodo.value.value)
        for nodo in ast.walk(ast.parse(codigo))
        if isinstance(nodo, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "PREFIJO_IDEMPOTENCIA" for t in nodo.targets)
        and isinstance(nodo.value, ast.Constant)
    ]


def leading_keys_de_idempotencia(permisos: Documento) -> set[str]:
    claves: set[str] = set()
    for sentencia in _lista(permisos.get("Statement")):
        recursos = [str(r) for r in _lista(sentencia.get("Resource"))]
        if not any(r.endswith("table/finanzas-idempotencia") for r in recursos):
            continue
        for operador, condiciones in sentencia.get("Condition", {}).items():
            if operador.endswith("StringLike"):
                claves |= {str(c) for c in _lista(condiciones.get("dynamodb:LeadingKeys"))}
    return claves


def problemas_de_prefijos(
    prefijos: dict[str, str], leading_por_rol: dict[str, set[str]]
) -> list[str]:
    """`prefijos`: API (`transacciones-api`) -> su PREFIJO_IDEMPOTENCIA (`transacciones-api.x`)."""
    problemas = []
    vistos: dict[str, str] = {}
    for api, prefijo in sorted(prefijos.items()):
        if prefijo in vistos:
            problemas.append(f"{api}: el prefijo {prefijo} ya lo usa {vistos[prefijo]}")
        vistos[prefijo] = api
        esperado = f"{prefijo.split('.')[0]}.*"
        if esperado not in leading_por_rol.get(api, set()):
            problemas.append(f"{api}: su LeadingKeys de idempotencia no incluye {esperado}")
    return problemas


def test_los_prefijos_de_idempotencia_son_unicos_y_coinciden_con_su_leading_keys() -> None:
    """FF-17 (estado.md, "Pendiente"): cada API con idempotencia, su propio prefijo y su
    `LeadingKeys` en `finanzas-idempotencia`."""
    prefijos: dict[str, str] = {}
    leading: dict[str, set[str]] = {}
    for archivo in sorted(CONTEXTOS.glob("*/entrada/dependencias.py")):
        encontrados = prefijos_de_idempotencia(archivo.read_text(encoding="utf-8"))
        if not encontrados:
            continue
        rol = f"finanzas-{encontrados[0].split('.')[0]}"
        api = encontrados[0].split(".")[0]
        prefijos[api] = encontrados[0]
        leading[api] = leading_keys_de_idempotencia(leer_json(POLITICAS / rol / "permisos.json"))

    assert len(prefijos) >= 5
    assert problemas_de_prefijos(prefijos, leading) == []


def test_el_comprobador_de_prefijos_detecta_un_prefijo_repetido() -> None:
    prefijos = {"a-api": "a-api.crear", "b-api": "a-api.crear"}
    leading = {"a-api": {"a-api.*"}, "b-api": {"a-api.*"}}

    assert problemas_de_prefijos(prefijos, leading) == [
        "b-api: el prefijo a-api.crear ya lo usa a-api",
    ]


def test_el_comprobador_de_prefijos_detecta_un_leading_keys_que_no_coincide() -> None:
    prefijos = {"tickets-api": "tickets-api.url"}

    assert problemas_de_prefijos(prefijos, {"tickets-api": {"tickets.*"}}) == [
        "tickets-api: su LeadingKeys de idempotencia no incluye tickets-api.*"
    ]
    assert problemas_de_prefijos(prefijos, {"tickets-api": {"tickets-api.*"}}) == []


def test_el_extractor_de_prefijos_lee_la_constante() -> None:
    codigo = 'import os\nPREFIJO_IDEMPOTENCIA = "x-api.crear"\nOTRO = "y"\n'

    assert prefijos_de_idempotencia(codigo) == ["x-api.crear"]
