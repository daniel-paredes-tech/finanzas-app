"""Construcción de los casos de uso del alta. Configuración por variables de entorno (CLAUDE.md
3.3): `ID_USER_POOL`, `PARAMETRO_HASH_CODIGO`, `MAX_PERSONAS` y `TEMA_AVISOS`."""

from __future__ import annotations

import os

import boto3

from plataforma.alta.aplicacion.admitir_registro import AdmitirRegistro
from plataforma.alta.aplicacion.suscribir_a_los_avisos import SuscribirALosAvisos
from plataforma.alta.infraestructura.contador_cognito import ContadorCognito
from plataforma.alta.infraestructura.hash_ssm import HashEnSSM
from plataforma.alta.infraestructura.suscripciones_sns import SuscripcionesSNS


def variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor


def admitir_registro_desde_entorno() -> AdmitirRegistro:
    # Sin region_name: en Lambda, boto3 toma la región del entorno (AWS_REGION).
    return AdmitirRegistro(
        HashEnSSM(boto3.client("ssm"), variable("PARAMETRO_HASH_CODIGO")),
        ContadorCognito(boto3.client("cognito-idp"), variable("ID_USER_POOL")),
        int(variable("MAX_PERSONAS")),
    )


def suscribir_desde_entorno() -> SuscribirALosAvisos:
    return SuscribirALosAvisos(SuscripcionesSNS(boto3.client("sns"), variable("TEMA_AVISOS")))
