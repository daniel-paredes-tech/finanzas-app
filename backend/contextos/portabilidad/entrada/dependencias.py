"""Construcción de los adaptadores y casos de uso de las Lambdas de portabilidad (ADR 0036).

Es el único sitio donde se eligen las implementaciones (DynamoDB, S3, reloj). La configuración
llega por variables de entorno (CLAUDE.md 3.3): `TABLA_DATOS`, `TABLA_IDEMPOTENCIA` (solo la
API), `BUCKET_PORTABILIDAD` y, opcionales, `CUPO_EXPORTACIONES_DIA` y `CUPO_IMPORTACIONES_DIA`
(3 por defecto, D6).
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from aws_lambda_powertools.utilities.idempotency import (
    DynamoDBPersistenceLayer,
    IdempotencyConfig,
)
from botocore.config import Config

from contextos.portabilidad.aplicacion.completar_si_procede import CompletarSiProcede
from contextos.portabilidad.aplicacion.confirmar_importacion import ConfirmarImportacion
from contextos.portabilidad.aplicacion.montar_exportacion import MontarExportacion
from contextos.portabilidad.aplicacion.obtener_exportacion import ObtenerExportacion
from contextos.portabilidad.aplicacion.obtener_importacion import ObtenerImportacion
from contextos.portabilidad.aplicacion.pedir_exportacion import LIMITE_DIARIO, PedirExportacion
from contextos.portabilidad.aplicacion.pedir_transacciones_importadas import (
    PedirTransaccionesImportadas,
)
from contextos.portabilidad.aplicacion.pedir_url_de_subida import PedirUrlDeSubida
from contextos.portabilidad.aplicacion.recoger_resultado import RecogerResultado
from contextos.portabilidad.aplicacion.reloj import Reloj
from contextos.portabilidad.aplicacion.validar_importacion import ValidarImportacion
from contextos.portabilidad.infraestructura.almacen_s3 import AlmacenS3
from contextos.portabilidad.infraestructura.reloj_sistema import ahora_utc
from contextos.portabilidad.infraestructura.repositorio_exportaciones_dynamodb import (
    RepositorioDeExportacionesDynamoDB,
)
from contextos.portabilidad.infraestructura.repositorio_importaciones_dynamodb import (
    RepositorioDeImportacionesDynamoDB,
)
from contextos.portabilidad.infraestructura.repositorio_solicitudes_dynamodb import (
    RepositorioDeSolicitudesDynamoDB,
)
from plataforma.cupo.entrada.cupo_http import Cupo, cupo_dynamodb

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient
    from mypy_boto3_s3.client import S3Client

# CLAUDE.md 3.5: las respuestas de los POST se guardan 24 h.
SEGUNDOS_IDEMPOTENCIA = 24 * 60 * 60
# Prefijos fijos de las claves de idempotencia, uno por POST: la política IAM del rol solo deja
# usar `portabilidad-api.*` (`dynamodb:LeadingKeys`, FF-17).
PREFIJO_IDEMPOTENCIA = "portabilidad-api.exportar"
PREFIJO_URL_SUBIDA = "portabilidad-api.url-subida"
PREFIJO_CONFIRMAR = "portabilidad-api.confirmar"

Correlacion = Callable[[], str | None]


@dataclass(frozen=True, slots=True)
class Dependencias:
    exportar: PedirExportacion
    obtener_exportacion: ObtenerExportacion
    pedir_subida: PedirUrlDeSubida
    obtener_importacion: ObtenerImportacion
    confirmar: ConfirmarImportacion
    persistencia_idempotencia: DynamoDBPersistenceLayer
    config_idempotencia: IdempotencyConfig
    cupo: Cupo  # ADR 0019, el general de la API
    reloj: Reloj = ahora_utc

    @classmethod
    def desde_entorno(cls, correlacion: Correlacion) -> Dependencias:
        return cls.con_clientes(
            boto3.client("dynamodb"),
            _s3(),
            tabla_datos=_variable("TABLA_DATOS"),
            tabla_idempotencia=_variable("TABLA_IDEMPOTENCIA"),
            bucket=_variable("BUCKET_PORTABILIDAD"),
            correlacion=correlacion,
        )

    @classmethod
    def con_clientes(
        cls,
        dynamodb: DynamoDBClient,
        s3: S3Client,
        tabla_datos: str,
        tabla_idempotencia: str,
        bucket: str,
        correlacion: Correlacion,
    ) -> Dependencias:
        exportaciones = RepositorioDeExportacionesDynamoDB(dynamodb, tabla_datos, correlacion)
        importaciones = RepositorioDeImportacionesDynamoDB(dynamodb, tabla_datos, correlacion)
        almacen = AlmacenS3(s3, bucket)
        return cls(
            exportar=PedirExportacion(
                exportaciones, ahora_utc, _entero("CUPO_EXPORTACIONES_DIA", LIMITE_DIARIO)
            ),
            obtener_exportacion=ObtenerExportacion(exportaciones, almacen, ahora_utc),
            pedir_subida=PedirUrlDeSubida(
                importaciones,
                almacen,
                ahora_utc,
                _entero("CUPO_IMPORTACIONES_DIA", LIMITE_DIARIO),
            ),
            obtener_importacion=ObtenerImportacion(importaciones, ahora_utc),
            confirmar=ConfirmarImportacion(importaciones, ahora_utc),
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


@dataclass(frozen=True, slots=True)
class CasosDeArchivos:
    """Los tres casos de uso de `finanzas-portabilidad-archivos`, uno por sufijo."""

    montar: MontarExportacion
    validar: ValidarImportacion
    recoger: RecogerResultado
    completar: CompletarSiProcede


def casos_de_archivos_desde_entorno() -> CasosDeArchivos:
    dynamodb = boto3.client("dynamodb")
    tabla = _variable("TABLA_DATOS")
    exportaciones = RepositorioDeExportacionesDynamoDB(dynamodb, tabla)
    importaciones = RepositorioDeImportacionesDynamoDB(dynamodb, tabla)
    almacen = AlmacenS3(_s3(), _variable("BUCKET_PORTABILIDAD"))
    return CasosDeArchivos(
        montar=MontarExportacion(exportaciones, almacen, ahora_utc),
        validar=ValidarImportacion(importaciones, almacen, ahora_utc),
        recoger=RecogerResultado(importaciones, almacen),
        completar=CompletarSiProcede(importaciones, almacen),
    )


@dataclass(frozen=True, slots=True)
class CasosDeEventos:
    """Los casos de uso de `finanzas-portabilidad-eventos`."""

    pedir: PedirTransaccionesImportadas
    completar: CompletarSiProcede


def casos_de_eventos_desde_entorno() -> CasosDeEventos:
    dynamodb = boto3.client("dynamodb")
    tabla = _variable("TABLA_DATOS")
    importaciones = RepositorioDeImportacionesDynamoDB(dynamodb, tabla)
    almacen = AlmacenS3(_s3(), _variable("BUCKET_PORTABILIDAD"))
    return CasosDeEventos(
        pedir=PedirTransaccionesImportadas(
            importaciones,
            RepositorioDeSolicitudesDynamoDB(dynamodb, tabla),
            almacen,
            ahora_utc,
            time.sleep,
        ),
        completar=CompletarSiProcede(importaciones, almacen),
    )


def _s3() -> S3Client:
    # Firma SigV4 y la URL regional del bucket: las URL firmadas van a
    # https://<bucket>.s3.<región>.amazonaws.com/.
    configuracion = Config(signature_version="s3v4", s3={"addressing_style": "virtual"})
    return boto3.client("s3", config=configuracion)


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor


def _entero(nombre: str, por_defecto: int) -> int:
    texto = os.environ.get(nombre)
    if texto is None:
        return por_defecto
    if not texto.isascii() or not texto.isdigit() or int(texto) < 1:
        raise ValueError(f"{nombre} debe ser un entero positivo.")
    return int(texto)
