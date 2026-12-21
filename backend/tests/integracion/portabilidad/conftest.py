"""Fixtures de portabilidad: el bucket de la mejora 05 en moto (dentro del mismo `mock_aws`)."""

import importlib
import os
from collections.abc import Iterator
from types import SimpleNamespace
from typing import Any

import boto3
import pytest
from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_s3.client import S3Client

# Antes de importar los handlers: Tracer y Metrics leen su configuración al crearse.
os.environ["POWERTOOLS_TRACE_DISABLED"] = "true"
os.environ["POWERTOOLS_METRICS_NAMESPACE"] = "finanzas-test"

BUCKET = "finanzas-portabilidad-test"


@pytest.fixture
def cliente_s3(tabla_datos: Table) -> S3Client:
    """Depende de `tabla_datos` para vivir dentro del mismo `mock_aws`."""
    s3 = boto3.client("s3", region_name="eu-south-2")
    s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "eu-south-2"})
    return s3


# Los módulos de entrada con caché de dependencias (se vacía antes y después de cada test).
_CON_CACHE = {
    "api": ("contextos.portabilidad.entrada.api", "_app"),
    "archivos": ("contextos.portabilidad.entrada.archivos", "_casos"),
    "eventos": ("contextos.portabilidad.entrada.eventos", "_casos"),
    "transacciones": ("contextos.transacciones.entrada.portabilidad", "_caso_de_uso"),
    "plantillas": ("contextos.plantillas.entrada.portabilidad", "_casos"),
    "presupuestos": ("contextos.presupuestos.entrada.portabilidad", "_casos"),
    "recurrentes": ("contextos.recurrentes.entrada.portabilidad", "_casos"),
    "solicitudes": ("contextos.transacciones.entrada.solicitudes", "_caso_de_uso"),
}


@pytest.fixture
def entorno(
    tabla_datos: Table,
    tabla_idempotencia: Table,
    cliente_s3: S3Client,
    cliente_dynamodb: DynamoDBClient,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[Any]:
    """Todas las entradas de la mejora 05 contra el mismo moto (ver `ayudas.Entorno`)."""
    from tests.integracion.portabilidad.ayudas import Entorno

    monkeypatch.setenv("TABLA_DATOS", tabla_datos.name)
    monkeypatch.setenv("TABLA_IDEMPOTENCIA", tabla_idempotencia.name)
    monkeypatch.setenv("BUCKET_PORTABILIDAD", BUCKET)
    modulos = {nombre: importlib.import_module(ruta) for nombre, (ruta, _) in _CON_CACHE.items()}
    for nombre, (_, cache) in _CON_CACHE.items():
        getattr(modulos[nombre], cache).cache_clear()
    # Sin esperas de verdad: 0,1 s entre solicitudes y 0,5 s entre mensajes de la cola.
    dependencias = importlib.import_module("contextos.portabilidad.entrada.dependencias")
    monkeypatch.setattr(dependencias, "time", SimpleNamespace(sleep=lambda _: None))
    monkeypatch.setattr(modulos["solicitudes"], "dormir", lambda _: None)
    yield Entorno(tabla_datos, cliente_dynamodb, cliente_s3, modulos)
    for nombre, (_, cache) in _CON_CACHE.items():
        getattr(modulos[nombre], cache).cache_clear()
