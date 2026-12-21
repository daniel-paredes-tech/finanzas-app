"""Construcción de los adaptadores y los casos de uso de la Lambda `finanzas-plantillas-api`.

Es el único sitio donde se eligen las implementaciones (DynamoDB, reloj del sistema) y se
inyectan en los casos de uso. La configuración llega por variables de entorno (CLAUDE.md 3.3).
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

from contextos.plantillas.aplicacion.actualizar_usos_de_plantilla import ActualizarUsosDePlantilla
from contextos.plantillas.aplicacion.crear_plantilla import CrearPlantilla
from contextos.plantillas.aplicacion.editar_plantilla import EditarPlantilla
from contextos.plantillas.aplicacion.eliminar_plantilla import EliminarPlantilla
from contextos.plantillas.aplicacion.exportar_plantillas import ExportarPlantillas
from contextos.plantillas.aplicacion.importar_plantillas import ImportarPlantillas
from contextos.plantillas.aplicacion.listar_plantillas import ListarPlantillas
from contextos.plantillas.aplicacion.listar_plantillas_con_usos import ListarPlantillasConUsos
from contextos.plantillas.aplicacion.obtener_plantilla import ObtenerPlantilla
from contextos.plantillas.infraestructura.almacen_partes_s3 import AlmacenDePartesS3
from contextos.plantillas.infraestructura.reloj_sistema import ahora_utc
from contextos.plantillas.infraestructura.repositorio_dynamodb import (
    RepositorioDePlantillasDynamoDB,
)
from contextos.plantillas.infraestructura.repositorio_usos_dynamodb import (
    RepositorioDeUsosDynamoDB,
)
from plataforma.cupo.entrada.cupo_http import Cupo, cupo_dynamodb

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

# CLAUDE.md 3.5: las respuestas de los POST se guardan 24 h (Powertools usa 1 h por defecto).
SEGUNDOS_IDEMPOTENCIA = 24 * 60 * 60
# Prefijo fijo de las claves de idempotencia (`<prefijo>#<hash>`). La política IAM del rol
# solo deja a esta Lambda usar las claves que empiezan así (`dynamodb:LeadingKeys`), igual que
# `transacciones-api.*` a la de transacciones: ninguna lee ni pisa las de la otra.
# Si se cambia, hay que cambiar también infra/politicas/finanzas-plantillas-api/.
PREFIJO_IDEMPOTENCIA = "plantillas-api.crear"


@dataclass(frozen=True, slots=True)
class Dependencias:
    crear: CrearPlantilla
    obtener: ObtenerPlantilla
    editar: EditarPlantilla
    eliminar: EliminarPlantilla
    listar: ListarPlantillasConUsos
    persistencia_idempotencia: DynamoDBPersistenceLayer
    config_idempotencia: IdempotencyConfig
    cupo: Cupo  # ADR 0019: cupo diario por persona, en la tabla de idempotencia

    @classmethod
    def desde_entorno(cls) -> Dependencias:
        # Sin region_name: en Lambda, boto3 toma la región del entorno (AWS_REGION).
        return cls.con_cliente(
            boto3.client("dynamodb"),
            tabla_datos=_variable("TABLA_DATOS"),
            tabla_idempotencia=_variable("TABLA_IDEMPOTENCIA"),
        )

    @classmethod
    def con_cliente(
        cls, cliente: DynamoDBClient, tabla_datos: str, tabla_idempotencia: str
    ) -> Dependencias:
        repositorio = RepositorioDePlantillasDynamoDB(cliente, tabla_datos)
        return cls(
            crear=CrearPlantilla(repositorio, ahora_utc),
            obtener=ObtenerPlantilla(repositorio),
            editar=EditarPlantilla(repositorio, ahora_utc),
            eliminar=EliminarPlantilla(repositorio),
            listar=ListarPlantillasConUsos(
                ListarPlantillas(repositorio), RepositorioDeUsosDynamoDB(cliente, tabla_datos)
            ),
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


def actualizar_usos_desde_entorno() -> ActualizarUsosDePlantilla:
    """El caso de uso de `finanzas-contador-usos-plantillas` (ADR 0018)."""
    return actualizar_usos(boto3.client("dynamodb"), _variable("TABLA_DATOS"))


def actualizar_usos(cliente: DynamoDBClient, tabla_datos: str) -> ActualizarUsosDePlantilla:
    return ActualizarUsosDePlantilla(RepositorioDeUsosDynamoDB(cliente, tabla_datos), ahora_utc)


@dataclass(frozen=True, slots=True)
class CasosDePortabilidad:
    """Los casos de uso de `finanzas-plantillas-portabilidad` (mejora 05, ADR 0036)."""

    exportar: ExportarPlantillas
    importar: ImportarPlantillas


def portabilidad_desde_entorno(
    avisar_acceso_denegado: Callable[[str], None],
) -> CasosDePortabilidad:
    """`TABLA_DATOS` y `BUCKET_PORTABILIDAD`. El aviso del 403 lo da el handler con su logger."""
    repositorio = RepositorioDePlantillasDynamoDB(
        boto3.client("dynamodb"), _variable("TABLA_DATOS")
    )
    almacen = AlmacenDePartesS3(
        boto3.client("s3"), _variable("BUCKET_PORTABILIDAD"), avisar_acceso_denegado
    )
    return CasosDePortabilidad(
        exportar=ExportarPlantillas(repositorio, almacen),
        importar=ImportarPlantillas(repositorio, almacen, ahora_utc),
    )


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
