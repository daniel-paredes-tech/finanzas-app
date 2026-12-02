"""0001: crea el ítem SISTEMA/CONFIG. Migración de prueba de la etapa 1 (docs/modelo-datos.md).

Idempotente por sí sola: escribe con attribute_not_exists(PK), así que repetirla no
duplica ni sobrescribe (ni siquiera cambia creadoEn).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from botocore.exceptions import ClientError

if TYPE_CHECKING:
    # Solo para mypy: boto3-stubs es de desarrollo y no existe en el runtime de Lambda.
    from mypy_boto3_dynamodb.service_resource import Table

DESCRIPCION = "Crea el ítem SISTEMA/CONFIG (migración de prueba de la etapa 1)"


def subir(tabla: Table) -> None:
    ahora = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    try:
        tabla.put_item(
            Item={
                "PK": "SISTEMA",
                "SK": "CONFIG",
                "tipoEntidad": "ConfiguracionSistema",
                "schemaVersion": 1,
                "creadoEn": ahora,
                "actualizadoEn": ahora,
                "descripcion": "Ítem de prueba de la migración 0001. Nadie lo lee.",
                "creadoPorMigracion": "0001",
            },
            ConditionExpression="attribute_not_exists(PK)",
        )
    except ClientError as error:
        if error.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        # Ya existía: no hay nada que hacer.
