"""Construcción de los adaptadores y los casos de uso de la Lambda `finanzas-transacciones-api`.

Es el único sitio donde se eligen las implementaciones (DynamoDB, reloj del sistema) y se
inyectan en los casos de uso. La configuración llega por variables de entorno (CLAUDE.md 3.3).
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from aws_lambda_powertools.utilities.idempotency import (
    DynamoDBPersistenceLayer,
    IdempotencyConfig,
)

from contextos.transacciones.aplicacion.crear_transaccion_solicitada import (
    CrearTransaccionSolicitada,
)
from contextos.transacciones.aplicacion.editar_transaccion import EditarTransaccion
from contextos.transacciones.aplicacion.eliminar_transaccion import EliminarTransaccion
from contextos.transacciones.aplicacion.exportar_transacciones import ExportarTransacciones
from contextos.transacciones.aplicacion.listar_transacciones_del_mes import (
    ListarTransaccionesDelMes,
)
from contextos.transacciones.aplicacion.obtener_transaccion import ObtenerTransaccion
from contextos.transacciones.aplicacion.registrar_transaccion import RegistrarTransaccion
from contextos.transacciones.infraestructura.almacen_partes_s3 import AlmacenDePartesS3
from contextos.transacciones.infraestructura.lector_dynamodb import LectorDeTransaccionesDynamoDB
from contextos.transacciones.infraestructura.reloj_sistema import ahora_utc
from contextos.transacciones.infraestructura.repositorio_dynamodb import (
    RepositorioDeTransaccionesDynamoDB,
)
from plataforma.cupo.entrada.cupo_http import Cupo, cupo_dynamodb

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

# CLAUDE.md 3.5: las respuestas de los POST se guardan 24 h. El valor por defecto de
# Powertools es 1 h (comprobado en su código, versión 3.41.0), así que hay que fijarlo.
SEGUNDOS_IDEMPOTENCIA = 24 * 60 * 60
# Prefijo fijo de las claves de idempotencia (`<prefijo>#<hash>`). La política IAM del rol
# solo deja a esta Lambda usar las claves que empiezan así (`dynamodb:LeadingKeys`): cuando
# otras Lambdas compartan finanzas-idempotencia, ninguna podrá leer ni pisar las de otra.
# Si se cambia, hay que cambiar también infra/politicas/finanzas-transacciones-api/.
PREFIJO_IDEMPOTENCIA = "transacciones-api.registrar"


@dataclass(frozen=True, slots=True)
class Dependencias:
    registrar: RegistrarTransaccion
    obtener: ObtenerTransaccion
    editar: EditarTransaccion
    eliminar: EliminarTransaccion
    listar: ListarTransaccionesDelMes
    persistencia_idempotencia: DynamoDBPersistenceLayer
    config_idempotencia: IdempotencyConfig
    cupo: Cupo  # ADR 0019: cupo diario por persona, en la tabla de idempotencia

    @classmethod
    def desde_entorno(cls, correlacion: Callable[[], str | None]) -> Dependencias:
        # Sin region_name: en Lambda, boto3 toma la región del entorno (AWS_REGION).
        return cls.con_cliente(
            boto3.client("dynamodb"),
            tabla_datos=_variable("TABLA_DATOS"),
            tabla_idempotencia=_variable("TABLA_IDEMPOTENCIA"),
            correlacion=correlacion,
        )

    @classmethod
    def con_cliente(
        cls,
        cliente: DynamoDBClient,
        tabla_datos: str,
        tabla_idempotencia: str,
        correlacion: Callable[[], str | None] = lambda: None,
    ) -> Dependencias:
        """`correlacion`: el `correlation_id` de la petición en curso, que el repositorio guarda
        en cada ítem para el publicador de eventos (ADR 0015)."""
        repositorio = RepositorioDeTransaccionesDynamoDB(
            cliente, tabla_datos, correlacion=correlacion
        )
        return cls(
            registrar=RegistrarTransaccion(repositorio, ahora_utc),
            obtener=ObtenerTransaccion(repositorio),
            editar=EditarTransaccion(repositorio, ahora_utc),
            eliminar=EliminarTransaccion(repositorio),
            listar=ListarTransaccionesDelMes(repositorio),
            persistencia_idempotencia=DynamoDBPersistenceLayer(
                table_name=tabla_idempotencia, boto3_client=cliente
            ),
            config_idempotencia=IdempotencyConfig(
                # La clave es (usuario, Idempotency-Key): la misma clave en dos usuarios no
                # choca. El cuerpo se compara aparte: misma clave y otro cuerpo → 422.
                event_key_jmespath="[usuario, clave]",
                payload_validation_jmespath="cuerpo",
                raise_on_no_idempotency_key=True,
                expires_after_seconds=SEGUNDOS_IDEMPOTENCIA,
            ),
            cupo=cupo_dynamodb(cliente, tabla_idempotencia),
        )


def crear_solicitadas_desde_entorno(
    correlacion: Callable[[], str | None],
) -> CrearTransaccionSolicitada:
    """El caso de uso de `finanzas-solicitudes-transacciones` (ADR 0005 y 0020)."""
    repositorio = RepositorioDeTransaccionesDynamoDB(
        boto3.client("dynamodb"), _variable("TABLA_DATOS"), correlacion=correlacion
    )
    return CrearTransaccionSolicitada(repositorio, ahora_utc)


def exportar_desde_entorno() -> ExportarTransacciones:
    """El caso de uso de `finanzas-transacciones-portabilidad` (mejora 05, ADR 0036):
    `TABLA_DATOS` y `BUCKET_PORTABILIDAD`."""
    return ExportarTransacciones(
        LectorDeTransaccionesDynamoDB(boto3.client("dynamodb"), _variable("TABLA_DATOS")),
        AlmacenDePartesS3(boto3.client("s3"), _variable("BUCKET_PORTABILIDAD")),
        time.sleep,
    )


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
