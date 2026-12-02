"""Adaptador: el registro de migraciones en `finanzas-datos` (PK = SISTEMA, SK = MIGRACION#NNNN)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from compartido.upcasters import CadenaDeUpcasters

if TYPE_CHECKING:
    # Solo para mypy: boto3-stubs es de desarrollo y no existe en el runtime de Lambda.
    from mypy_boto3_dynamodb.service_resource import Table

_PK = "SISTEMA"
_PREFIJO_SK = "MIGRACION#"
_CADENA = CadenaDeUpcasters("Migracion", version_actual=1, pasos={})


def _ahora_utc() -> datetime:
    return datetime.now(UTC)


class RegistroDeMigracionesDynamoDB:
    """Implementa el puerto RegistroDeMigraciones."""

    def __init__(self, tabla: Table, ahora: Callable[[], datetime] = _ahora_utc) -> None:
        self._tabla = tabla
        self._ahora = ahora

    def aplicadas(self) -> set[int]:
        # ConsistentRead: una lectura fuerte ve las escrituras de hace milisegundos.
        # Cuesta el doble, pero aquí son pocos ítems y no queremos un "casi seguro".
        consulta: dict[str, Any] = {
            "KeyConditionExpression": Key("PK").eq(_PK) & Key("SK").begins_with(_PREFIJO_SK),
            "ConsistentRead": True,
        }
        numeros: set[int] = set()
        while True:
            respuesta = self._tabla.query(**consulta)
            for item in respuesta["Items"]:
                actual = _CADENA.actualizar(item)
                numeros.add(int(str(actual["SK"]).removeprefix(_PREFIJO_SK)))
            # Una Query devuelve como mucho 1 MB: si hay más, sigue desde la última clave.
            siguiente = respuesta.get("LastEvaluatedKey")
            if siguiente is None:
                return numeros
            consulta["ExclusiveStartKey"] = siguiente

    def registrar(self, numero: int, descripcion: str) -> bool:
        ahora = self._ahora().astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        try:
            self._tabla.put_item(
                Item={
                    "PK": _PK,
                    "SK": f"{_PREFIJO_SK}{numero:04d}",
                    "tipoEntidad": _CADENA.tipo_entidad,
                    "schemaVersion": _CADENA.version_actual,
                    "creadoEn": ahora,
                    "actualizadoEn": ahora,
                    "aplicadaEn": ahora,
                    "descripcion": descripcion,
                },
                # Si dos ejecuciones compiten, solo una escribe el registro.
                ConditionExpression="attribute_not_exists(PK)",
            )
        except ClientError as error:
            if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return False
            raise
        return True
