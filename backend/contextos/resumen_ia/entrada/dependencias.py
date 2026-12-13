"""Construcción de los adaptadores y casos de uso de las Lambdas de resumen-ia (ADR 0026).

Es el único sitio donde se eligen las implementaciones (DynamoDB, Bedrock, SNS, reloj). La
configuración llega por variables de entorno (CLAUDE.md 3.3): `TABLA_DATOS`, `ARN_TEMA_AVISOS`
e `ID_MODELO` (el perfil de inferencia `eu.`, ADR 0003).
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config

from contextos.resumen_ia.aplicacion.generar_resumenes_del_mes import GenerarResumenesDelMes
from contextos.resumen_ia.aplicacion.guardar_copia_del_resumen import GuardarCopiaDelResumen
from contextos.resumen_ia.aplicacion.reloj import Reloj
from contextos.resumen_ia.infraestructura.copias_dynamodb import CopiasDeResumenDynamoDB
from contextos.resumen_ia.infraestructura.marcas_dynamodb import MarcasDeEnvioDynamoDB
from contextos.resumen_ia.infraestructura.notificador_sns import NotificadorSNS
from contextos.resumen_ia.infraestructura.redactor_bedrock import RedactorBedrock
from contextos.resumen_ia.infraestructura.reloj_sistema import ahora_utc

if TYPE_CHECKING:
    from mypy_boto3_bedrock_runtime.client import BedrockRuntimeClient
    from mypy_boto3_dynamodb.client import DynamoDBClient
    from mypy_boto3_sns.client import SNSClient

# Bedrock: unos pocos reintentos con espera (modo adaptive) ante un límite de peticiones; si
# siguen fallando, la persona cuenta como fallida y Lambda reintenta la invocación más tarde.
_CONFIG_BEDROCK = Config(retries={"max_attempts": 4, "mode": "adaptive"}, read_timeout=30)
# SNS sin reintentos: reintentar un timeout de lectura podría publicar dos veces. Lo que falla
# se reintenta con la invocación, y lo incierto no se repite (notificador_sns.py).
_CONFIG_SNS = Config(retries={"total_max_attempts": 1, "mode": "standard"}, read_timeout=10)


def guardar_copia_desde_entorno() -> GuardarCopiaDelResumen:
    return guardar_copia_con_clientes(boto3.client("dynamodb"), _variable("TABLA_DATOS"))


def guardar_copia_con_clientes(
    dynamodb: DynamoDBClient, tabla_datos: str, reloj: Reloj = ahora_utc
) -> GuardarCopiaDelResumen:
    return GuardarCopiaDelResumen(CopiasDeResumenDynamoDB(dynamodb, tabla_datos, reloj))


def generar_desde_entorno() -> GenerarResumenesDelMes:
    return generar_con_clientes(
        boto3.client("dynamodb"),
        boto3.client("bedrock-runtime", config=_CONFIG_BEDROCK),
        boto3.client("sns", config=_CONFIG_SNS),
        tabla_datos=_variable("TABLA_DATOS"),
        arn_tema=_variable("ARN_TEMA_AVISOS"),
        id_modelo=_variable("ID_MODELO"),
    )


def generar_con_clientes(
    dynamodb: DynamoDBClient,
    bedrock: BedrockRuntimeClient,
    sns: SNSClient,
    *,
    tabla_datos: str,
    arn_tema: str,
    id_modelo: str,
    reloj: Reloj = ahora_utc,
) -> GenerarResumenesDelMes:
    return GenerarResumenesDelMes(
        CopiasDeResumenDynamoDB(dynamodb, tabla_datos, reloj),
        MarcasDeEnvioDynamoDB(dynamodb, tabla_datos, reloj),
        RedactorBedrock(bedrock, id_modelo),
        NotificadorSNS(sns, arn_tema),
        reloj,
    )


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre, "")
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
