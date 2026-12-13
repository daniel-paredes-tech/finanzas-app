"""Construcción de los adaptadores y casos de uso de las Lambdas de importacion (ADR 0020).

Es el único sitio donde se eligen las implementaciones (DynamoDB, S3, reloj). La configuración
llega por variables de entorno (CLAUDE.md 3.3): `TABLA_DATOS`, `TABLA_IDEMPOTENCIA` y
`BUCKET_IMPORTACIONES`.
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from aws_lambda_powertools.utilities.idempotency import (
    DynamoDBPersistenceLayer,
    IdempotencyConfig,
)
from botocore.config import Config

from contextos.importacion.aplicacion.obtener_importacion import ObtenerImportacion
from contextos.importacion.aplicacion.pedir_url_de_subida import PedirUrlDeSubida
from contextos.importacion.aplicacion.procesar_archivo import ProcesarArchivo
from contextos.importacion.aplicacion.proyectar_huella import ProyectarHuella
from contextos.importacion.aplicacion.reloj import Reloj
from contextos.importacion.infraestructura.almacen_s3 import AlmacenS3
from contextos.importacion.infraestructura.reloj_sistema import ahora_utc
from contextos.importacion.infraestructura.repositorio_huellas_dynamodb import (
    RepositorioDeHuellasDynamoDB,
)
from contextos.importacion.infraestructura.repositorio_importaciones_dynamodb import (
    RepositorioDeImportacionesDynamoDB,
)
from contextos.importacion.infraestructura.repositorio_solicitudes_dynamodb import (
    RepositorioDeSolicitudesDynamoDB,
)
from plataforma.cupo.entrada.cupo_http import Cupo, cupo_dynamodb

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient
    from mypy_boto3_s3.client import S3Client

# CLAUDE.md 3.5: las respuestas de los POST se guardan 24 h.
SEGUNDOS_IDEMPOTENCIA = 24 * 60 * 60
# Prefijo fijo de las claves de idempotencia: la política IAM del rol solo deja usar estas
# (`dynamodb:LeadingKeys`), como `transacciones-api.*` y `plantillas-api.*`.
PREFIJO_IDEMPOTENCIA = "importacion-api.url"


@dataclass(frozen=True, slots=True)
class Dependencias:
    pedir: PedirUrlDeSubida
    obtener: ObtenerImportacion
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
            bucket=_variable("BUCKET_IMPORTACIONES"),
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
        importaciones = RepositorioDeImportacionesDynamoDB(dynamodb, tabla_datos)
        return cls(
            pedir=PedirUrlDeSubida(importaciones, AlmacenS3(s3, bucket), ahora_utc),
            obtener=ObtenerImportacion(importaciones),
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


def procesar_archivo_desde_entorno() -> ProcesarArchivo:
    """El caso de uso de `finanzas-procesador-importacion`."""
    dynamodb = boto3.client("dynamodb")
    tabla = _variable("TABLA_DATOS")
    return ProcesarArchivo(
        RepositorioDeImportacionesDynamoDB(dynamodb, tabla),
        AlmacenS3(_s3(), _variable("BUCKET_IMPORTACIONES")),
        RepositorioDeSolicitudesDynamoDB(dynamodb, tabla),
        RepositorioDeHuellasDynamoDB(dynamodb, tabla),
        ahora_utc,
        time.sleep,
    )


def proyectar_huella_desde_entorno() -> ProyectarHuella:
    """El caso de uso de `finanzas-proyector-huellas-importacion`."""
    return ProyectarHuella(
        RepositorioDeHuellasDynamoDB(boto3.client("dynamodb"), _variable("TABLA_DATOS")),
        ahora_utc,
    )


def _s3() -> S3Client:
    # Firma SigV4 y la URL regional del bucket: la presigned POST va a
    # https://<bucket>.s3.eu-south-2.amazonaws.com/.
    configuracion = Config(signature_version="s3v4", s3={"addressing_style": "virtual"})
    return boto3.client("s3", config=configuracion)


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
