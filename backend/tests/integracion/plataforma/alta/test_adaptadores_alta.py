"""Adaptadores del alta contra moto: SSM (hash del código), Cognito (contar cuentas) y SNS
(suscribir con el filtro por `sub`). ADR 0030."""

import json
from collections.abc import Iterator

import boto3
import pytest
from botocore.stub import Stubber
from moto import mock_aws

from plataforma.alta.dominio.codigo_invitacion import hash_de
from plataforma.alta.infraestructura.contador_cognito import ContadorCognito
from plataforma.alta.infraestructura.hash_ssm import HashEnSSM
from plataforma.alta.infraestructura.suscripciones_sns import SuscripcionesSNS

REGION = "eu-south-2"
SUB = "8a1b2c3d-0000-7000-8000-000000000001"


@pytest.fixture(autouse=True)
def aws() -> Iterator[None]:
    with mock_aws():
        yield


def test_lee_el_hash_y_none_si_no_hay_parametro() -> None:
    ssm = boto3.client("ssm", region_name=REGION)
    instantes = iter([0.0, 61.0])  # la segunda lectura, pasado el minuto en memoria
    adaptador = HashEnSSM(ssm, "/finanzas/alta/hash-codigo", reloj=lambda: next(instantes))
    assert adaptador.leer() is None

    ssm.put_parameter(Name="/finanzas/alta/hash-codigo", Value=hash_de("x"), Type="String")

    assert adaptador.leer() == hash_de("x")


def test_el_hash_se_guarda_60_segundos_en_memoria() -> None:
    ssm = boto3.client("ssm", region_name=REGION)
    ssm.put_parameter(Name="/p", Value=hash_de("viejo"), Type="String")
    instante = [0.0]
    adaptador = HashEnSSM(ssm, "/p", reloj=lambda: instante[0])
    assert adaptador.leer() == hash_de("viejo")

    ssm.put_parameter(Name="/p", Value=hash_de("nuevo"), Type="String", Overwrite=True)
    instante[0] = 59.0
    assert adaptador.leer() == hash_de("viejo")  # aún en memoria
    instante[0] = 60.0
    assert adaptador.leer() == hash_de("nuevo")


def test_cuenta_todas_las_cuentas_en_varias_paginas_sin_pedir_atributos() -> None:
    """Con el Stubber de botocore (moto necesita joserfc para Cognito): comprueba además que no
    se piden atributos (ni emails) y que sigue el `PaginationToken`."""
    cognito = boto3.client("cognito-idp", region_name=REGION)
    pool = "eu-south-2_EVKzVxutg"
    usuario = {"Username": "u", "UserStatus": "UNCONFIRMED"}
    with Stubber(cognito) as stubber:
        stubber.add_response(
            "list_users",
            {"Users": [usuario, usuario], "PaginationToken": "siguiente"},
            {"UserPoolId": pool, "AttributesToGet": []},
        )
        stubber.add_response(
            "list_users",
            {"Users": [usuario]},
            {"UserPoolId": pool, "AttributesToGet": [], "PaginationToken": "siguiente"},
        )

        assert ContadorCognito(cognito, pool).contar() == 3
        stubber.assert_no_pending_responses()


def test_suscribe_con_el_filtro_de_su_sub_y_sin_duplicar() -> None:
    sns = boto3.client("sns", region_name=REGION)
    tema = sns.create_topic(Name="finanzas-avisos")["TopicArn"]
    adaptador = SuscripcionesSNS(sns, tema)

    adaptador.suscribir("persona@example.com", SUB)
    adaptador.suscribir("persona@example.com", SUB)

    (suscripcion,) = sns.list_subscriptions_by_topic(TopicArn=tema)["Subscriptions"]
    assert suscripcion["Endpoint"] == "persona@example.com"
    atributos = sns.get_subscription_attributes(SubscriptionArn=suscripcion["SubscriptionArn"])
    assert json.loads(atributos["Attributes"]["FilterPolicy"]) == {"usuarioId": [SUB]}
    # Compacto, como el `tojson` de invitar-persona.sh (SNS compara los atributos al repetir).
    assert atributos["Attributes"]["FilterPolicy"] == f'{{"usuarioId":["{SUB}"]}}'
    assert atributos["Attributes"]["FilterPolicyScope"] == "MessageAttributes"
