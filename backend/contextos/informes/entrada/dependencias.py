"""Construcción de los adaptadores y casos de uso de las Lambdas de informes.

Es el único sitio donde se eligen las implementaciones (DynamoDB, reloj del sistema). La
configuración llega por variables de entorno (CLAUDE.md 3.3).
"""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING

import boto3

from contextos.informes.aplicacion.actualizar_indice_de_etiquetas import (
    ActualizarIndiceDeEtiquetas,
)
from contextos.informes.aplicacion.obtener_comparativa import ObtenerComparativa
from contextos.informes.aplicacion.obtener_evolucion import ObtenerEvolucion
from contextos.informes.aplicacion.obtener_proyeccion import ObtenerProyeccion
from contextos.informes.aplicacion.obtener_resumen_del_mes import ObtenerResumenDelMes
from contextos.informes.aplicacion.proyectar_transaccion import ProyectarTransaccion
from contextos.informes.aplicacion.recalcular_resumen_del_mes import RecalcularResumenDelMes
from contextos.informes.infraestructura.recurrentes_pendientes_cero import SinRecurrentesTodavia
from contextos.informes.infraestructura.reloj_sistema import ahora_utc
from contextos.informes.infraestructura.repositorio_copias_dynamodb import (
    RepositorioDeCopiasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_indice_etiquetas_dynamodb import (
    RepositorioDeIndiceDeEtiquetasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_resumenes_dynamodb import (
    RepositorioDeResumenesDynamoDB,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient


def proyectar_transaccion(
    cliente: DynamoDBClient,
    tabla_datos: str,
    correlacion: Callable[[], str | None] = lambda: None,
) -> ProyectarTransaccion:
    copias = RepositorioDeCopiasDynamoDB(cliente, tabla_datos)
    resumenes = RepositorioDeResumenesDynamoDB(cliente, tabla_datos, correlacion=correlacion)
    recalcular = RecalcularResumenDelMes(resumenes, copias, ahora_utc)
    return ProyectarTransaccion(copias, recalcular, ahora_utc)


def actualizar_indice_de_etiquetas(
    cliente: DynamoDBClient, tabla_datos: str
) -> ActualizarIndiceDeEtiquetas:
    return ActualizarIndiceDeEtiquetas(
        RepositorioDeIndiceDeEtiquetasDynamoDB(cliente, tabla_datos), ahora_utc
    )


@dataclass(frozen=True, slots=True)
class Consultas:
    """Los casos de uso de la API de informes (solo leen) y el reloj para validar `hoy`."""

    resumen: ObtenerResumenDelMes
    evolucion: ObtenerEvolucion
    proyeccion: ObtenerProyeccion
    comparativa: ObtenerComparativa
    reloj: Callable[[], datetime]


def consultas(cliente: DynamoDBClient, tabla_datos: str) -> Consultas:
    """Leen `SUMMARY#` (resumen, evolución, comparativa) e `INFTX#` (proyección, ADR 0021)."""
    resumenes = RepositorioDeResumenesDynamoDB(cliente, tabla_datos)
    copias = RepositorioDeCopiasDynamoDB(cliente, tabla_datos)
    return Consultas(
        resumen=ObtenerResumenDelMes(resumenes),
        evolucion=ObtenerEvolucion(resumenes),
        proyeccion=ObtenerProyeccion(copias, SinRecurrentesTodavia()),
        comparativa=ObtenerComparativa(resumenes),
        reloj=ahora_utc,
    )


def cliente_dynamodb() -> DynamoDBClient:
    # Sin region_name: en Lambda, boto3 toma la región del entorno (AWS_REGION).
    return boto3.client("dynamodb")


def variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
