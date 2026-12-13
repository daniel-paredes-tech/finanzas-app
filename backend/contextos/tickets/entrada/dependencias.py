"""Construcción de los adaptadores y casos de uso de las Lambdas de tickets (ADR 0024 y 0025).

Es el único sitio donde se eligen las implementaciones (DynamoDB, S3, Bedrock, reloj). La
configuración llega por variables de entorno (CLAUDE.md 3.3): `TABLA_DATOS`,
`TABLA_IDEMPOTENCIA`, `BUCKET_TICKETS` e `ID_MODELO` (el perfil de inferencia `eu.`, ADR 0003).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from aws_lambda_powertools.utilities.idempotency import (
    DynamoDBPersistenceLayer,
    IdempotencyConfig,
)
from botocore.config import Config

from contextos.tickets.aplicacion.eliminar_ticket import EliminarTicket
from contextos.tickets.aplicacion.listar_tickets import ListarTickets
from contextos.tickets.aplicacion.marcar_confirmado import MarcarConfirmado
from contextos.tickets.aplicacion.obtener_ticket import ObtenerTicket
from contextos.tickets.aplicacion.pedir_url_de_subida import PedirUrlDeSubida
from contextos.tickets.aplicacion.procesar_foto import ProcesarFoto
from contextos.tickets.aplicacion.reloj import Reloj
from contextos.tickets.infraestructura.almacen_s3 import AlmacenS3
from contextos.tickets.infraestructura.extractor_bedrock import ExtractorBedrock
from contextos.tickets.infraestructura.reloj_sistema import ahora_utc
from contextos.tickets.infraestructura.repositorio_dynamodb import RepositorioDeTicketsDynamoDB
from plataforma.cupo.entrada.cupo_http import Cupo, cupo_dynamodb

if TYPE_CHECKING:
    from mypy_boto3_bedrock_runtime.client import BedrockRuntimeClient
    from mypy_boto3_dynamodb.client import DynamoDBClient
    from mypy_boto3_s3.client import S3Client

# CLAUDE.md 3.5: las respuestas de los POST se guardan 24 h.
SEGUNDOS_IDEMPOTENCIA = 24 * 60 * 60
# Prefijo fijo de las claves de idempotencia: la política IAM del rol solo deja usar estas
# (`dynamodb:LeadingKeys`), como `importacion-api.url`.
PREFIJO_IDEMPOTENCIA = "tickets-api.url"


@dataclass(frozen=True, slots=True)
class Dependencias:
    pedir: PedirUrlDeSubida
    listar: ListarTickets
    obtener: ObtenerTicket
    eliminar: EliminarTicket
    persistencia_idempotencia: DynamoDBPersistenceLayer
    config_idempotencia: IdempotencyConfig
    cupo: Cupo  # ADR 0019
    # La hora para el estado que se muestra (mantenimiento 01, B2: el plazo de procesado).
    reloj: Reloj = ahora_utc

    @classmethod
    def desde_entorno(cls) -> Dependencias:
        return cls.con_clientes(
            boto3.client("dynamodb"),
            _s3(),
            tabla_datos=_variable("TABLA_DATOS"),
            tabla_idempotencia=_variable("TABLA_IDEMPOTENCIA"),
            bucket=_variable("BUCKET_TICKETS"),
        )

    @classmethod
    def con_clientes(
        cls,
        dynamodb: DynamoDBClient,
        s3: S3Client,
        tabla_datos: str,
        tabla_idempotencia: str,
        bucket: str,
    ) -> Dependencias:
        tickets = RepositorioDeTicketsDynamoDB(dynamodb, tabla_datos)
        almacen = AlmacenS3(s3, bucket)
        return cls(
            pedir=PedirUrlDeSubida(tickets, almacen, ahora_utc),
            listar=ListarTickets(tickets),
            obtener=ObtenerTicket(tickets),
            eliminar=EliminarTicket(tickets, almacen),
            persistencia_idempotencia=DynamoDBPersistenceLayer(
                table_name=tabla_idempotencia, boto3_client=dynamodb
            ),
            config_idempotencia=IdempotencyConfig(
                event_key_jmespath="[usuario, clave]",
                payload_validation_jmespath="cuerpo",
                raise_on_no_idempotency_key=True,
                expires_after_seconds=SEGUNDOS_IDEMPOTENCIA,
            ),
            cupo=cupo_dynamodb(dynamodb, tabla_idempotencia),
        )


def procesar_foto_desde_entorno() -> ProcesarFoto:
    """El caso de uso de `finanzas-procesador-tickets`."""
    return procesar_foto_con_clientes(
        boto3.client("dynamodb"),
        _s3(),
        _bedrock(),
        tabla_datos=_variable("TABLA_DATOS"),
        bucket=_variable("BUCKET_TICKETS"),
        id_modelo=_variable("ID_MODELO"),
    )


def procesar_foto_con_clientes(
    dynamodb: DynamoDBClient,
    s3: S3Client,
    bedrock: BedrockRuntimeClient,
    tabla_datos: str,
    bucket: str,
    id_modelo: str,
) -> ProcesarFoto:
    return ProcesarFoto(
        RepositorioDeTicketsDynamoDB(dynamodb, tabla_datos),
        AlmacenS3(s3, bucket),
        ExtractorBedrock(bedrock, id_modelo),
        ahora_utc,
    )


def marcar_confirmado_desde_entorno() -> MarcarConfirmado:
    """El caso de uso de `finanzas-tickets-eventos`."""
    return MarcarConfirmado(
        RepositorioDeTicketsDynamoDB(boto3.client("dynamodb"), _variable("TABLA_DATOS")),
        ahora_utc,
    )


def _s3() -> S3Client:
    # Firma SigV4 y la URL regional del bucket: la presigned POST va a
    # https://<bucket>.s3.eu-south-2.amazonaws.com/.
    configuracion = Config(signature_version="s3v4", s3={"addressing_style": "virtual"})
    return boto3.client("s3", config=configuracion)


def _bedrock() -> BedrockRuntimeClient:
    # Pocos reintentos internos: si Bedrock limita, mejor que reintente la cola (con su espera)
    # que alargar la invocación. 45 s de lectura: la prueba real tardó 1,3 s.
    configuracion = Config(retries={"max_attempts": 2, "mode": "standard"}, read_timeout=45)
    return boto3.client("bedrock-runtime", config=configuracion)


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
