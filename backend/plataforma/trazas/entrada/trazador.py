"""El `Tracer` de Powertools que usan todas las Lambdas con trazas (ADR 0042).

El SDK de X-Ray apunta en cada llamada a S3 su clave, su prefijo y su bucket. En este proyecto
las claves empiezan por el `sub` de la persona (`<sub>/<id>.csv`), que no debe salir de la tabla y
los buckets de datos. Sin S3 en la lista de parámetros del SDK, la traza conserva el servicio, la
operación, la duración y el error, que es lo que sirve para depurar.

De DynamoDB, SNS y SQS el SDK solo guarda nombres de recursos y opciones, nunca claves ni valores.
"""

from aws_lambda_powertools import Tracer
from aws_xray_sdk.ext import boto_utils  # type: ignore[import-untyped]


def trazador(servicio: str) -> Tracer:
    boto_utils.whitelist["services"].pop("s3", None)
    return Tracer(service=servicio)
