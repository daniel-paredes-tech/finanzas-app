"""Construcción de los adaptadores del borrado (ADR 0027).

La configuración llega por variables de entorno (CLAUDE.md 3.3), que fija
`scripts/borrar-usuario.sh`: `TABLA_DATOS`, `BUCKET_TICKETS`, `BUCKET_IMPORTACIONES`,
`BUCKET_PORTABILIDAD` (enmienda del ADR 0027, mejora 05), `ARN_TEMA_AVISOS` y `USER_POOL_ID`.
La región, `AWS_REGION`.
"""

from __future__ import annotations

import os
import time

import boto3

from plataforma.borrado.aplicacion.borrar_usuario import BorrarUsuario
from plataforma.borrado.aplicacion.hacer_inventario import HacerInventario
from plataforma.borrado.infraestructura.archivos_s3 import ArchivosS3
from plataforma.borrado.infraestructura.colas_sqs import ColasDelProyectoSQS
from plataforma.borrado.infraestructura.cuenta_cognito import CuentaCognito
from plataforma.borrado.infraestructura.datos_dynamodb import DatosDelUsuarioDynamoDB
from plataforma.borrado.infraestructura.suscripciones_sns import SuscripcionesSNS


def desde_entorno() -> tuple[HacerInventario, BorrarUsuario]:
    region = _variable("AWS_REGION")
    datos = DatosDelUsuarioDynamoDB(
        boto3.client("dynamodb", region_name=region), _variable("TABLA_DATOS")
    )
    s3 = boto3.client("s3", region_name=region)
    archivos = [
        ArchivosS3(s3, _variable("BUCKET_TICKETS"), "tickets"),
        ArchivosS3(s3, _variable("BUCKET_IMPORTACIONES"), "importaciones"),
        ArchivosS3(s3, _variable("BUCKET_PORTABILIDAD"), "portabilidad"),
    ]
    suscripciones = SuscripcionesSNS(
        boto3.client("sns", region_name=region), _variable("ARN_TEMA_AVISOS")
    )
    cuenta = CuentaCognito(
        boto3.client("cognito-idp", region_name=region), _variable("USER_POOL_ID")
    )
    colas = ColasDelProyectoSQS(boto3.client("sqs", region_name=region))
    return (
        HacerInventario(datos, archivos, suscripciones, cuenta, colas),
        BorrarUsuario(datos, archivos, suscripciones, cuenta, colas, time.sleep),
    )


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre, "")
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
