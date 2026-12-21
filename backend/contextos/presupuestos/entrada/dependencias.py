"""Construcción de los adaptadores y los casos de uso de las Lambdas de presupuestos.

Es el único sitio donde se eligen las implementaciones (DynamoDB, SNS, relojes). La
configuración llega por variables de entorno (CLAUDE.md 3.3).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3

from contextos.presupuestos.aplicacion.avisar_presupuestos_superados import (
    AvisarPresupuestosSuperados,
)
from contextos.presupuestos.aplicacion.cambiar_limite import CambiarLimite
from contextos.presupuestos.aplicacion.crear_presupuesto import CrearPresupuesto
from contextos.presupuestos.aplicacion.eliminar_presupuesto import EliminarPresupuesto
from contextos.presupuestos.aplicacion.exportar_presupuestos import ExportarPresupuestos
from contextos.presupuestos.aplicacion.importar_presupuestos import ImportarPresupuestos
from contextos.presupuestos.aplicacion.listar_presupuestos import ListarPresupuestos
from contextos.presupuestos.aplicacion.obtener_presupuesto import ObtenerPresupuesto
from contextos.presupuestos.infraestructura.almacen_partes_s3 import AlmacenDePartesS3
from contextos.presupuestos.infraestructura.marcas_dynamodb import MarcasDeAvisoDynamoDB
from contextos.presupuestos.infraestructura.notificador_sns import NotificadorSNS
from contextos.presupuestos.infraestructura.reloj_sistema import (
    ahora_utc,
    mes_actual_peninsular,
)
from contextos.presupuestos.infraestructura.repositorio_dynamodb import (
    RepositorioDePresupuestosDynamoDB,
)
from plataforma.cupo.entrada.cupo_http import Cupo, cupo_dynamodb

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient
    from mypy_boto3_sns.client import SNSClient


@dataclass(frozen=True, slots=True)
class Dependencias:
    """Las de `finanzas-presupuestos-api`. Sin idempotencia de Powertools: no hay `POST`."""

    crear: CrearPresupuesto
    cambiar: CambiarLimite
    obtener: ObtenerPresupuesto
    eliminar: EliminarPresupuesto
    listar: ListarPresupuestos
    cupo: Cupo  # ADR 0019: cupo diario por persona, en la tabla de idempotencia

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
        repositorio = RepositorioDePresupuestosDynamoDB(cliente, tabla_datos)
        return cls(
            crear=CrearPresupuesto(repositorio, ahora_utc),
            cambiar=CambiarLimite(repositorio, ahora_utc),
            obtener=ObtenerPresupuesto(repositorio),
            eliminar=EliminarPresupuesto(repositorio),
            listar=ListarPresupuestos(repositorio),
            cupo=cupo_dynamodb(cliente, tabla_idempotencia),
        )


def avisar_desde_entorno() -> AvisarPresupuestosSuperados:
    """El caso de uso de `finanzas-alertas-presupuesto`."""
    return avisar(
        boto3.client("dynamodb"),
        boto3.client("sns"),
        tabla_datos=_variable("TABLA_DATOS"),
        arn_tema=_variable("ARN_TEMA_AVISOS"),
    )


def avisar(
    cliente_dynamodb: DynamoDBClient, cliente_sns: SNSClient, tabla_datos: str, arn_tema: str
) -> AvisarPresupuestosSuperados:
    return AvisarPresupuestosSuperados(
        RepositorioDePresupuestosDynamoDB(cliente_dynamodb, tabla_datos),
        MarcasDeAvisoDynamoDB(cliente_dynamodb, tabla_datos, ahora_utc),
        NotificadorSNS(cliente_sns, arn_tema),
        mes_actual_peninsular,
    )


@dataclass(frozen=True, slots=True)
class CasosDePortabilidad:
    """Los casos de uso de `finanzas-presupuestos-portabilidad` (mejora 05, ADR 0036)."""

    exportar: ExportarPresupuestos
    importar: ImportarPresupuestos


def portabilidad_desde_entorno(
    avisar_acceso_denegado: Callable[[str], None],
) -> CasosDePortabilidad:
    """`TABLA_DATOS` y `BUCKET_PORTABILIDAD`. El aviso del 403 lo da el handler con su logger."""
    cliente = boto3.client("dynamodb")
    tabla = _variable("TABLA_DATOS")
    repositorio = RepositorioDePresupuestosDynamoDB(cliente, tabla)
    marcas = MarcasDeAvisoDynamoDB(cliente, tabla, ahora_utc)
    almacen = AlmacenDePartesS3(
        boto3.client("s3"), _variable("BUCKET_PORTABILIDAD"), avisar_acceso_denegado
    )
    return CasosDePortabilidad(
        exportar=ExportarPresupuestos(repositorio, marcas, almacen, ahora_utc),
        importar=ImportarPresupuestos(repositorio, marcas, almacen, ahora_utc),
    )


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
