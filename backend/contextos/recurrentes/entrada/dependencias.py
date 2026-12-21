"""Construcción de los adaptadores y los casos de uso de las Lambdas de recurrentes.

Es el único sitio donde se eligen las implementaciones (DynamoDB, relojes). La configuración
llega por variables de entorno (CLAUDE.md 3.3).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from aws_lambda_powertools.utilities.idempotency import (
    DynamoDBPersistenceLayer,
    IdempotencyConfig,
)

from contextos.recurrentes.aplicacion.crear_recurrente import CrearRecurrente
from contextos.recurrentes.aplicacion.editar_recurrente import EditarRecurrente
from contextos.recurrentes.aplicacion.eliminar_recurrente import EliminarRecurrente
from contextos.recurrentes.aplicacion.exportar_recurrentes import ExportarRecurrentes
from contextos.recurrentes.aplicacion.generar_recurrentes_del_dia import (
    GenerarRecurrentesDelDia,
)
from contextos.recurrentes.aplicacion.importar_recurrentes import ImportarRecurrentes
from contextos.recurrentes.aplicacion.listar_recurrentes import ListarRecurrentes
from contextos.recurrentes.aplicacion.obtener_recurrente import ObtenerRecurrente
from contextos.recurrentes.infraestructura.almacen_partes_s3 import AlmacenDePartesS3
from contextos.recurrentes.infraestructura.generacion_dynamodb import GeneracionDynamoDB
from contextos.recurrentes.infraestructura.reloj_sistema import ahora_utc
from contextos.recurrentes.infraestructura.repositorio_dynamodb import (
    RepositorioDeRecurrentesDynamoDB,
)
from plataforma.cupo.entrada.cupo_http import Cupo, cupo_dynamodb

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

# CLAUDE.md 3.5: las respuestas de los POST se guardan 24 h.
SEGUNDOS_IDEMPOTENCIA = 24 * 60 * 60
# Prefijo fijo de las claves de idempotencia (`<prefijo>#<hash>`): la política IAM del rol solo
# deja a esta Lambda usar las claves que empiezan así (`dynamodb:LeadingKeys`).
# Si se cambia, hay que cambiar también infra/politicas/finanzas-recurrentes-api/.
PREFIJO_IDEMPOTENCIA = "recurrentes-api.crear"


@dataclass(frozen=True, slots=True)
class Dependencias:
    crear: CrearRecurrente
    obtener: ObtenerRecurrente
    editar: EditarRecurrente
    eliminar: EliminarRecurrente
    listar: ListarRecurrentes
    persistencia_idempotencia: DynamoDBPersistenceLayer
    config_idempotencia: IdempotencyConfig
    cupo: Cupo  # ADR 0019

    @classmethod
    def desde_entorno(cls) -> Dependencias:
        return cls.con_cliente(
            boto3.client("dynamodb"),
            tabla_datos=_variable("TABLA_DATOS"),
            tabla_idempotencia=_variable("TABLA_IDEMPOTENCIA"),
        )

    @classmethod
    def con_cliente(
        cls, cliente: DynamoDBClient, tabla_datos: str, tabla_idempotencia: str
    ) -> Dependencias:
        repositorio = RepositorioDeRecurrentesDynamoDB(cliente, tabla_datos)
        return cls(
            crear=CrearRecurrente(repositorio, ahora_utc),
            obtener=ObtenerRecurrente(repositorio),
            editar=EditarRecurrente(repositorio, ahora_utc),
            eliminar=EliminarRecurrente(repositorio),
            listar=ListarRecurrentes(repositorio),
            persistencia_idempotencia=DynamoDBPersistenceLayer(
                table_name=tabla_idempotencia, boto3_client=cliente
            ),
            config_idempotencia=IdempotencyConfig(
                # La clave es (usuario, Idempotency-Key); el cuerpo se compara aparte (422).
                event_key_jmespath="[usuario, clave]",
                payload_validation_jmespath="cuerpo",
                raise_on_no_idempotency_key=True,
                expires_after_seconds=SEGUNDOS_IDEMPOTENCIA,
            ),
            cupo=cupo_dynamodb(cliente, tabla_idempotencia),
        )


def generar_desde_entorno() -> GenerarRecurrentesDelDia:
    """El caso de uso de `finanzas-ejecutor-recurrentes`."""
    return generar(boto3.client("dynamodb"), _variable("TABLA_DATOS"))


def generar(cliente: DynamoDBClient, tabla_datos: str) -> GenerarRecurrentesDelDia:
    return GenerarRecurrentesDelDia(GeneracionDynamoDB(cliente, tabla_datos, ahora_utc))


@dataclass(frozen=True, slots=True)
class CasosDePortabilidad:
    """Los casos de uso de `finanzas-recurrentes-portabilidad` (mejora 05, ADR 0036)."""

    exportar: ExportarRecurrentes
    importar: ImportarRecurrentes


def portabilidad_desde_entorno(
    avisar_acceso_denegado: Callable[[str], None],
) -> CasosDePortabilidad:
    """`TABLA_DATOS` y `BUCKET_PORTABILIDAD`. El aviso del 403 lo da el handler con su logger."""
    repositorio = RepositorioDeRecurrentesDynamoDB(
        boto3.client("dynamodb"), _variable("TABLA_DATOS")
    )
    almacen = AlmacenDePartesS3(
        boto3.client("s3"), _variable("BUCKET_PORTABILIDAD"), avisar_acceso_denegado
    )
    return CasosDePortabilidad(
        exportar=ExportarRecurrentes(repositorio, almacen),
        importar=ImportarRecurrentes(repositorio, almacen, ahora_utc),
    )


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
