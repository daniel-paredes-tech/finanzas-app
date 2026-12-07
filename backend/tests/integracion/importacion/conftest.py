"""Fixtures de importacion: el bucket de los CSV en moto (dentro del mismo mock_aws)."""

import os

import boto3
import pytest
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_s3.client import S3Client

# Antes de importar los handlers: Tracer y Metrics leen su configuración al crearse.
os.environ["POWERTOOLS_TRACE_DISABLED"] = "true"
os.environ["POWERTOOLS_METRICS_NAMESPACE"] = "finanzas-test"

BUCKET = "finanzas-importaciones-test"


@pytest.fixture
def cliente_s3(tabla_datos: Table) -> S3Client:
    """Depende de `tabla_datos` para vivir dentro del mismo `mock_aws`."""
    s3 = boto3.client("s3", region_name="eu-south-2")
    s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "eu-south-2"})
    return s3
