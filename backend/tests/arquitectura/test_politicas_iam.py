"""Fitness functions de IAM sobre las plantillas de Terraform (ADR 0035 y 0040): FF-14 y FF-17.

- FF-14: mínimo privilegio, sin comodines injustificados (CLAUDE.md 4, "Seguridad").
- FF-17: prefijos de idempotencia únicos y alineados con su `LeadingKeys` (estado.md, "Pendiente").

FF-15 (confianzas) y FF-16 (corte de Budgets) están en `infra/terraform/tests/`.
"""

import ast
from typing import Any

from tests.arquitectura.analisis import (
    CONTEXTOS,
    politicas_de_lambda,
    problemas_de_excepciones,
)

Documento = dict[str, Any]

SUFIJO_SIN_RECURSO = "NoAdmiteRestringirPorRecurso"
SIN_RECURSO = {"xray:PutTraceSegments", "xray:PutTelemetryRecords", "dynamodb:ListStreams"}

# Roles cuya política admite algo que la regla general rechaza, con su motivo.
EXCEPCIONES_IAM: dict[str, str] = {}


def _lista(valor: Any) -> list[Any]:
    if valor is None:
        return []
    return valor if isinstance(valor, list) else [valor]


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
    politicas = politicas_de_lambda()
    assert len(politicas) >= 29
    problemas = []
    for nombre, permisos in politicas.items():
        if nombre in EXCEPCIONES_IAM:
            continue
        problemas += problemas_de_comodines(nombre, permisos)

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
    politicas = politicas_de_lambda()
    prefijos: dict[str, str] = {}
    leading: dict[str, set[str]] = {}
    for archivo in sorted(CONTEXTOS.glob("*/entrada/dependencias.py")):
        encontrados = prefijos_de_idempotencia(archivo.read_text(encoding="utf-8"))
        if not encontrados:
            continue
        rol = f"finanzas-{encontrados[0].split('.')[0]}"
        api = encontrados[0].split(".")[0]
        prefijos[api] = encontrados[0]
        leading[api] = leading_keys_de_idempotencia(politicas[rol])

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
