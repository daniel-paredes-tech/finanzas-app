"""Adaptador: las importaciones (`IMPORT#<id>`) y su cupo (`IMPORTCUPO#<día>`), ADR 0020.

Formato de `IMPORT#` (schemaVersion 1): tipoEntidad = Importacion, id, estado, creadaEn,
actualizadaEn, etagArchivo (desde que se reserva: el archivo que se procesa, revisión S-B1; es
opcional y lo lee solo la condición, así que no sube schemaVersion) y, al terminar, el informe
(filasTotales, nuevas, yaImportadas, posiblesDuplicadas, errores, motivoRechazo).
El cupo: importaciones (contador) y expiraEn (TTL).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from compartido.enteros import a_entero
from contextos.importacion.dominio.errores import ImportacionYaExiste, LimiteDeImportaciones
from contextos.importacion.dominio.extracto import ErrorDeFila
from contextos.importacion.dominio.importacion import (
    Estado,
    Importacion,
    Informe,
    PosibleDuplicada,
)
from contextos.importacion.infraestructura.dynamo import (
    CONDICION_FALLIDA,
    TRANSACCION_CANCELADA,
    codigo,
    escribir,
    instante,
    leer,
    leer_instante,
    pk,
)
from contextos.importacion.infraestructura.esquemas import (
    IMPORTACION,
    ItemDeImportacionCorrupto,
    actualizar,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

PREFIJO = "IMPORT#"
PREFIJO_CUPO = "IMPORTCUPO#"


class RepositorioDeImportacionesDynamoDB:
    def __init__(self, cliente: DynamoDBClient, nombre_tabla: str) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla

    def crear_con_cupo(
        self, usuario_id: str, importacion: Importacion, dia: date, limite: int
    ) -> None:
        caduca = datetime.combine(dia, time.min, tzinfo=UTC) + timedelta(days=2)
        try:
            self._cliente.transact_write_items(
                TransactItems=[
                    {
                        "Put": {
                            "TableName": self._tabla,
                            "Item": escribir(_item(usuario_id, importacion)),
                            "ConditionExpression": "attribute_not_exists(PK)",
                        }
                    },
                    {
                        "Update": {
                            "TableName": self._tabla,
                            "Key": escribir(
                                {"PK": pk(usuario_id), "SK": f"{PREFIJO_CUPO}{dia.isoformat()}"}
                            ),
                            "UpdateExpression": "ADD importaciones :uno SET expiraEn = :caduca",
                            "ConditionExpression": (
                                "attribute_not_exists(importaciones) OR importaciones < :limite"
                            ),
                            "ExpressionAttributeValues": escribir(
                                {":uno": 1, ":limite": limite, ":caduca": int(caduca.timestamp())}
                            ),
                        }
                    },
                ]
            )
        except ClientError as error:
            if codigo(error) != TRANSACCION_CANCELADA:
                raise
            codigos = [m.get("Code") for m in error.response.get("CancellationReasons", [])]
            if codigos[:1] == ["ConditionalCheckFailed"]:
                raise ImportacionYaExiste() from None
            if codigos[1:2] == ["ConditionalCheckFailed"]:
                raise LimiteDeImportaciones() from None
            raise

    def obtener(self, usuario_id: str, id_: str) -> Importacion | None:
        respuesta = self._cliente.get_item(
            TableName=self._tabla, Key=self._clave(usuario_id, id_), ConsistentRead=True
        )
        crudo = respuesta.get("Item")
        return None if crudo is None else _desde_item(actualizar(IMPORTACION, leer(crudo)))

    def empezar_proceso(self, usuario_id: str, id_: str, etag: str, ahora: datetime) -> bool:
        try:
            self._cliente.update_item(
                TableName=self._tabla,
                Key=self._clave(usuario_id, id_),
                UpdateExpression=(
                    "SET estado = :procesando, actualizadaEn = :ahora, etagArchivo = :etag"
                ),
                # Esperando el archivo, o un reintento con **el mismo** archivo. La condición y la
                # escritura son atómicas: dos eventos a la vez no pueden reservarla los dos.
                ConditionExpression=(
                    "estado = :esperando OR (estado = :procesando AND etagArchivo = :etag)"
                ),
                ExpressionAttributeValues=escribir(
                    {
                        ":procesando": Estado.PROCESANDO.value,
                        ":esperando": Estado.ESPERANDO_ARCHIVO.value,
                        ":ahora": instante(ahora),
                        ":etag": etag,
                    }
                ),
            )
        except ClientError as error:
            if codigo(error) == CONDICION_FALLIDA:
                return False  # no existe, ya terminó o procesa otro archivo
            raise
        return True

    def terminar(
        self, usuario_id: str, id_: str, estado: Estado, informe: Informe, ahora: datetime
    ) -> None:
        valores = {":estado": estado.value, ":ahora": instante(ahora), ":procesando": "PROCESANDO"}
        valores |= {f":{k}": v for k, v in _informe_a_item(informe).items()}
        asignaciones = ", ".join(f"{k} = :{k}" for k in _informe_a_item(informe))
        try:
            self._cliente.update_item(
                TableName=self._tabla,
                Key=self._clave(usuario_id, id_),
                UpdateExpression=f"SET estado = :estado, actualizadaEn = :ahora, {asignaciones}",
                ConditionExpression="estado = :procesando",
                ExpressionAttributeValues=escribir(valores),
            )
        except ClientError as error:
            if codigo(error) != CONDICION_FALLIDA:
                raise
            # Ya no está procesándose: otro intento la terminó con el mismo resultado.

    def _clave(self, usuario_id: str, id_: str) -> dict[str, Any]:
        return escribir({"PK": pk(usuario_id), "SK": f"{PREFIJO}{id_}"})


def _item(usuario_id: str, importacion: Importacion) -> dict[str, Any]:
    return {
        "PK": pk(usuario_id),
        "SK": f"{PREFIJO}{importacion.id}",
        "tipoEntidad": IMPORTACION.tipo_entidad,
        "schemaVersion": IMPORTACION.version_actual,
        "id": importacion.id,
        "estado": importacion.estado.value,
        "creadaEn": instante(importacion.creada_en),
        "actualizadaEn": instante(importacion.creada_en),
    }


def _informe_a_item(informe: Informe) -> dict[str, Any]:
    item: dict[str, Any] = {
        "filasTotales": informe.filas_totales,
        "nuevas": informe.nuevas,
        "yaImportadas": informe.ya_importadas,
        "posiblesDuplicadas": [
            {
                "fila": p.fila,
                "fecha": p.fecha.isoformat(),
                "importeCentimos": p.importe_centimos,
                "concepto": p.concepto,
                "parecidaA": p.parecida_a,
            }
            for p in informe.posibles_duplicadas
        ],
        "errores": [{"fila": e.fila, "motivo": e.motivo} for e in informe.errores],
    }
    if informe.motivo_rechazo is not None:
        item["motivoRechazo"] = informe.motivo_rechazo
    return item


def _desde_item(item: dict[str, Any]) -> Importacion:
    """El ítem ya actualizado, como `Importacion`. Un error solo lleva su clase: el mensaje de
    `date.fromisoformat` o de un `Enum` incluiría el valor (una fecha de un movimiento)."""
    try:
        return _importacion(item)
    except (KeyError, TypeError, ValueError) as error:
        raise ItemDeImportacionCorrupto(
            f"Importacion no válida ({type(error).__name__})."
        ) from None


def _importacion(item: dict[str, Any]) -> Importacion:
    informe = Informe()
    if "filasTotales" in item:
        informe = Informe(
            filas_totales=a_entero(item["filasTotales"], "filasTotales"),
            nuevas=a_entero(item["nuevas"], "nuevas"),
            ya_importadas=a_entero(item["yaImportadas"], "yaImportadas"),
            posibles_duplicadas=tuple(
                PosibleDuplicada(
                    fila=a_entero(p["fila"], "fila"),
                    fecha=date.fromisoformat(p["fecha"]),
                    importe_centimos=a_entero(p["importeCentimos"], "importeCentimos"),
                    concepto=str(p["concepto"]),
                    parecida_a=str(p["parecidaA"]),
                )
                for p in item.get("posiblesDuplicadas", [])
            ),
            errores=tuple(
                ErrorDeFila(a_entero(e["fila"], "fila"), str(e["motivo"]))
                for e in item.get("errores", [])
            ),
            motivo_rechazo=item.get("motivoRechazo"),
        )
    return Importacion(
        id=str(item["id"]),
        estado=Estado(item["estado"]),
        creada_en=leer_instante(item["creadaEn"]),
        informe=informe,
    )
