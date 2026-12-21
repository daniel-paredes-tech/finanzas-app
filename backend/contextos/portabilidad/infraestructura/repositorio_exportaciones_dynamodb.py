"""Adaptador: las exportaciones (`EXPORT#<id>`) y su cupo (`PORTCUPO#<día>`), plan 4.

Formato de `EXPORT#` (schemaVersion 1): tipoEntidad = Exportacion, id, estado, formatVersion,
partesEsperadas, creadoEn, actualizadoEn, correlationId, expiraEn (2 días) y, al terminar,
listaEn, recuento y tamanoBytes, o motivoFallo. Sin `version`: solo cambia por transiciones
condicionales de estado. El cupo (sin `tipoEntidad`, ADR 0035): exportaciones e importaciones
(contadores) y expiraEn.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from compartido.enteros import a_entero
from contextos.portabilidad.dominio.errores import CupoAgotado, ExportacionYaExiste
from contextos.portabilidad.dominio.exportacion import Estado, Exportacion
from contextos.portabilidad.dominio.formato import FORMAT_VERSION_ACTUAL
from contextos.portabilidad.dominio.recuento import Recuento
from contextos.portabilidad.infraestructura.dynamo import (
    CONDICION_FALLIDA,
    TRANSACCION_CANCELADA,
    codigo,
    escribir,
    instante,
    leer,
    leer_instante,
    pk,
)
from contextos.portabilidad.infraestructura.esquemas import (
    EXPORTACION,
    ItemDePortabilidadCorrupto,
    actualizar,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

PREFIJO = "EXPORT#"
PREFIJO_CUPO = "PORTCUPO#"
DIAS_DE_VIDA = 2


class RepositorioDeExportacionesDynamoDB:
    def __init__(
        self,
        cliente: DynamoDBClient,
        nombre_tabla: str,
        correlacion: Callable[[], str | None] = lambda: None,
    ) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._correlacion = correlacion

    def crear_con_cupo(
        self, usuario_id: str, exportacion: Exportacion, dia: date, limite: int
    ) -> None:
        operaciones: list[Any] = [
            {
                "Put": {
                    "TableName": self._tabla,
                    "Item": escribir(self._item(usuario_id, exportacion)),
                    "ConditionExpression": "attribute_not_exists(PK)",
                }
            },
            contar_en_el_cupo(self._tabla, usuario_id, dia, limite, "exportaciones"),
        ]
        try:
            self._cliente.transact_write_items(TransactItems=operaciones)
        except ClientError as error:
            if codigo(error) != TRANSACCION_CANCELADA:
                raise
            codigos = [m.get("Code") for m in error.response.get("CancellationReasons", [])]
            if codigos[:1] == ["ConditionalCheckFailed"]:
                raise ExportacionYaExiste() from None
            if codigos[1:2] == ["ConditionalCheckFailed"]:
                raise CupoAgotado() from None
            raise

    def obtener(self, usuario_id: str, id_: str) -> Exportacion | None:
        respuesta = self._cliente.get_item(
            TableName=self._tabla, Key=self._clave(usuario_id, id_), ConsistentRead=True
        )
        crudo = respuesta.get("Item")
        return None if crudo is None else _desde_item(actualizar(EXPORTACION, leer(crudo)))

    def marcar_lista(
        self, usuario_id: str, id_: str, ahora: datetime, recuento: Recuento, tamano_bytes: int
    ) -> bool:
        return self._cambiar(
            usuario_id,
            id_,
            "SET estado = :nuevo, listaEn = :ahora, actualizadoEn = :ahora, "
            "recuento = :recuento, tamanoBytes = :tamano",
            {
                ":nuevo": Estado.LISTA.value,
                ":ahora": instante(ahora),
                ":recuento": _recuento_a_item(recuento),
                ":tamano": tamano_bytes,
            },
        )

    def marcar_fallida(self, usuario_id: str, id_: str, motivo: str) -> bool:
        return self._cambiar(
            usuario_id,
            id_,
            "SET estado = :nuevo, motivoFallo = :motivo",
            {":nuevo": Estado.FALLIDA.value, ":motivo": motivo},
        )

    def _cambiar(self, usuario_id: str, id_: str, expresion: str, valores: dict[str, Any]) -> bool:
        try:
            self._cliente.update_item(
                TableName=self._tabla,
                Key=self._clave(usuario_id, id_),
                UpdateExpression=expresion,
                ConditionExpression="estado = :preparando",
                ExpressionAttributeValues=escribir(
                    valores | {":preparando": Estado.PREPARANDO.value}
                ),
            )
        except ClientError as error:
            if codigo(error) == CONDICION_FALLIDA:
                return False  # no existe o ya no está preparando (otra montadora ganó)
            raise
        return True

    def _clave(self, usuario_id: str, id_: str) -> dict[str, Any]:
        return escribir({"PK": pk(usuario_id), "SK": f"{PREFIJO}{id_}"})

    def _item(self, usuario_id: str, exportacion: Exportacion) -> dict[str, Any]:
        creada = instante(exportacion.creada_en)
        caduca = exportacion.creada_en + timedelta(days=DIAS_DE_VIDA)
        item: dict[str, Any] = {
            "PK": pk(usuario_id),
            "SK": f"{PREFIJO}{exportacion.id}",
            "tipoEntidad": EXPORTACION.tipo_entidad,
            "schemaVersion": EXPORTACION.version_actual,
            "id": exportacion.id,
            "estado": exportacion.estado.value,
            "formatVersion": FORMAT_VERSION_ACTUAL,
            "partesEsperadas": list(exportacion.partes_esperadas),
            "creadoEn": creada,
            "actualizadoEn": creada,
            "expiraEn": int(caduca.timestamp()),
        }
        correlacion = self._correlacion()
        if correlacion:
            item["correlationId"] = correlacion
        return item


def contar_en_el_cupo(
    tabla: str, usuario_id: str, dia: date, limite: int, contador: str
) -> dict[str, Any]:
    """La operación `Update` del cupo del día (`PORTCUPO#`), para una TransactWriteItems."""
    caduca = datetime.combine(dia, time.min, tzinfo=UTC) + timedelta(days=DIAS_DE_VIDA)
    return {
        "Update": {
            "TableName": tabla,
            "Key": escribir({"PK": pk(usuario_id), "SK": f"{PREFIJO_CUPO}{dia.isoformat()}"}),
            "UpdateExpression": "ADD #c :uno SET expiraEn = :caduca",
            "ConditionExpression": "attribute_not_exists(#c) OR #c < :limite",
            "ExpressionAttributeNames": {"#c": contador},
            "ExpressionAttributeValues": escribir(
                {":uno": 1, ":limite": limite, ":caduca": int(caduca.timestamp())}
            ),
        }
    }


def _recuento_a_item(recuento: Recuento) -> dict[str, int]:
    return {
        "transacciones": recuento.transacciones,
        "plantillas": recuento.plantillas,
        "presupuestos": recuento.presupuestos,
        "recurrentes": recuento.recurrentes,
    }


def recuento_de_item(valor: Any) -> Recuento:
    return Recuento(
        a_entero(valor["transacciones"], "transacciones"),
        a_entero(valor["plantillas"], "plantillas"),
        a_entero(valor["presupuestos"], "presupuestos"),
        a_entero(valor["recurrentes"], "recurrentes"),
    )


def _desde_item(item: dict[str, Any]) -> Exportacion:
    """Un error solo lleva su clase, nunca valores del ítem."""
    try:
        return Exportacion(
            id=str(item["id"]),
            estado=Estado(item["estado"]),
            creada_en=leer_instante(item["creadoEn"]),
            partes_esperadas=tuple(str(p) for p in item["partesEsperadas"]),
            lista_en=leer_instante(item["listaEn"]) if "listaEn" in item else None,
            recuento=recuento_de_item(item["recuento"]) if "recuento" in item else None,
            tamano_bytes=(
                a_entero(item["tamanoBytes"], "tamanoBytes") if "tamanoBytes" in item else None
            ),
            motivo_fallo=str(item["motivoFallo"]) if "motivoFallo" in item else None,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ItemDePortabilidadCorrupto(
            f"Exportacion no válida ({type(error).__name__})."
        ) from None
