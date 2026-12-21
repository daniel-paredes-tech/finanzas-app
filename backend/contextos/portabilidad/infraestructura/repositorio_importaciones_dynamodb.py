"""Adaptador: las importaciones de portabilidad (`IMPORTCOMPLETA#<id>`) y su cupo, plan 4.

Formato (schemaVersion 2; la v1 no tenía `resumen.descartes`): tipoEntidad = ImportacionCompleta,
id, estado, creadoEn, actualizadoEn, correlationId, expiraEn (7 días), resultados (mapa) y, según el
estado, etagArchivo, resumen, motivoRechazo, validadaEn y confirmadaEn. Sin `version`: cada cambio
es una transición condicional al estado actual. Cada resultado se escribe con `SET resultados.#c =
:r` y `attribute_not_exists(resultados.#c)`: el primero gana.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from botocore.exceptions import ClientError

from compartido.enteros import a_entero
from contextos.portabilidad.dominio.descartes import Descartes
from contextos.portabilidad.dominio.errores import CupoAgotado, ImportacionYaExiste
from contextos.portabilidad.dominio.importacion_completa import (
    PLAZO_PARA_CONFIRMAR,
    Estado,
    ImportacionCompleta,
)
from contextos.portabilidad.dominio.partes import PARTES
from contextos.portabilidad.dominio.resultados import (
    Resultado,
    ResultadoDeParte,
    ResultadoDeTransacciones,
)
from contextos.portabilidad.dominio.resumen import Resumen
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
    IMPORTACION_COMPLETA,
    ItemDePortabilidadCorrupto,
    actualizar,
)
from contextos.portabilidad.infraestructura.repositorio_exportaciones_dynamodb import (
    contar_en_el_cupo,
    recuento_de_item,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

PREFIJO = "IMPORTCOMPLETA#"
DIAS_DE_VIDA = 7


class RepositorioDeImportacionesDynamoDB:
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
        self, usuario_id: str, importacion: ImportacionCompleta, dia: date, limite: int
    ) -> None:
        operaciones: list[Any] = [
            {
                "Put": {
                    "TableName": self._tabla,
                    "Item": escribir(self._item(usuario_id, importacion)),
                    "ConditionExpression": "attribute_not_exists(PK)",
                }
            },
            contar_en_el_cupo(self._tabla, usuario_id, dia, limite, "importaciones"),
        ]
        try:
            self._cliente.transact_write_items(TransactItems=operaciones)
        except ClientError as error:
            if codigo(error) != TRANSACCION_CANCELADA:
                raise
            codigos = [m.get("Code") for m in error.response.get("CancellationReasons", [])]
            if codigos[:1] == ["ConditionalCheckFailed"]:
                raise ImportacionYaExiste() from None
            if codigos[1:2] == ["ConditionalCheckFailed"]:
                raise CupoAgotado() from None
            raise

    def obtener(self, usuario_id: str, id_: str) -> ImportacionCompleta | None:
        respuesta = self._cliente.get_item(
            TableName=self._tabla, Key=self._clave(usuario_id, id_), ConsistentRead=True
        )
        crudo = respuesta.get("Item")
        if crudo is None:
            return None
        return _desde_item(actualizar(IMPORTACION_COMPLETA, leer(crudo)))

    def empezar_validacion(self, usuario_id: str, id_: str, etag: str, ahora: datetime) -> bool:
        return self._actualizar(
            usuario_id,
            id_,
            "SET estado = :validando, etagArchivo = :etag, actualizadoEn = :ahora",
            # Esperando el archivo, o la misma notificación otra vez (el mismo archivo).
            "estado = :esperando OR (estado = :validando AND etagArchivo = :etag)",
            {
                ":validando": Estado.VALIDANDO.value,
                ":esperando": Estado.ESPERANDO_ARCHIVO.value,
                ":etag": etag,
                ":ahora": instante(ahora),
            },
        )

    def dejar_borrador(self, usuario_id: str, id_: str, resumen: Resumen, ahora: datetime) -> bool:
        return self._actualizar(
            usuario_id,
            id_,
            "SET estado = :nuevo, resumen = :resumen, validadaEn = :ahora, actualizadoEn = :ahora",
            "estado = :validando",
            {
                ":nuevo": Estado.BORRADOR.value,
                ":resumen": _resumen_a_item(resumen),
                ":ahora": instante(ahora),
                ":validando": Estado.VALIDANDO.value,
            },
        )

    def rechazar(self, usuario_id: str, id_: str, motivo: str) -> bool:
        return self._actualizar(
            usuario_id,
            id_,
            "SET estado = :nuevo, motivoRechazo = :motivo",
            "estado = :validando",
            {
                ":nuevo": Estado.RECHAZADA.value,
                ":motivo": motivo,
                ":validando": Estado.VALIDANDO.value,
            },
        )

    def confirmar(self, usuario_id: str, id_: str, ahora: datetime) -> bool:
        valores: dict[str, Any] = {
            ":nuevo": Estado.CONFIRMADA.value,
            ":borrador": Estado.BORRADOR.value,
            ":ahora": instante(ahora),
            # Antes de validadaEn + 12 h: validadaEn > ahora - 12 h (los instantes se ordenan
            # igual como texto, porque tienen siempre el mismo formato).
            ":desde": instante(ahora - PLAZO_PARA_CONFIRMAR),
            ":vacio": {},
        }
        expresion = (
            "SET estado = :nuevo, confirmadaEn = :ahora, actualizadoEn = :ahora, "
            "resultados = if_not_exists(resultados, :vacio)"
        )
        correlacion = self._correlacion()
        if correlacion:
            expresion += ", correlationId = :correlacion"
            valores[":correlacion"] = correlacion
        return self._actualizar(
            usuario_id, id_, expresion, "estado = :borrador AND validadaEn > :desde", valores
        )

    def guardar_resultado(
        self, usuario_id: str, id_: str, contexto: str, resultado: Resultado
    ) -> bool:
        return self._actualizar(
            usuario_id,
            id_,
            "SET resultados.#c = :resultado",
            "attribute_exists(PK) AND attribute_not_exists(resultados.#c)",
            {":resultado": _resultado_a_item(resultado)},
            {"#c": contexto},
        )

    def completar(self, usuario_id: str, id_: str) -> bool:
        return self._actualizar(
            usuario_id,
            id_,
            "SET estado = :nuevo",
            "estado = :confirmada",
            {":nuevo": Estado.COMPLETADA.value, ":confirmada": Estado.CONFIRMADA.value},
        )

    def _actualizar(
        self,
        usuario_id: str,
        id_: str,
        expresion: str,
        condicion: str,
        valores: dict[str, Any],
        nombres: dict[str, str] | None = None,
    ) -> bool:
        parametros: dict[str, Any] = {
            "TableName": self._tabla,
            "Key": self._clave(usuario_id, id_),
            "UpdateExpression": expresion,
            "ConditionExpression": condicion,
            "ExpressionAttributeValues": escribir(valores),
        }
        if nombres:
            parametros["ExpressionAttributeNames"] = nombres
        try:
            self._cliente.update_item(**parametros)
        except ClientError as error:
            if codigo(error) == CONDICION_FALLIDA:
                return False  # no existe o su estado ya es otro
            raise
        return True

    def _clave(self, usuario_id: str, id_: str) -> dict[str, Any]:
        return escribir({"PK": pk(usuario_id), "SK": f"{PREFIJO}{id_}"})

    def _item(self, usuario_id: str, importacion: ImportacionCompleta) -> dict[str, Any]:
        creada = instante(importacion.creada_en)
        caduca = importacion.creada_en + timedelta(days=DIAS_DE_VIDA)
        item: dict[str, Any] = {
            "PK": pk(usuario_id),
            "SK": f"{PREFIJO}{importacion.id}",
            "tipoEntidad": IMPORTACION_COMPLETA.tipo_entidad,
            "schemaVersion": IMPORTACION_COMPLETA.version_actual,
            "id": importacion.id,
            "estado": importacion.estado.value,
            "creadoEn": creada,
            "actualizadoEn": creada,
            "resultados": {},
            "expiraEn": int(caduca.timestamp()),
        }
        correlacion = self._correlacion()
        if correlacion:
            item["correlationId"] = correlacion
        return item


def _resumen_a_item(resumen: Resumen) -> dict[str, Any]:
    recuento = resumen.recuento
    return {
        "formatVersion": resumen.format_version,
        "exportadoEn": instante(resumen.exportado_en),
        "recuento": {
            "transacciones": recuento.transacciones,
            "plantillas": recuento.plantillas,
            "presupuestos": recuento.presupuestos,
            "recurrentes": recuento.recurrentes,
        },
        "primeraFecha": _fecha(resumen.primera_fecha),
        "ultimaFecha": _fecha(resumen.ultima_fecha),
        "descartes": {c: _descartes(resumen.descartes_de(c)) for c in PARTES},
    }


def _descartes(descartes: Descartes) -> dict[str, Any]:
    return {"noValidos": descartes.no_validos, "motivos": list(descartes.motivos)}


def _fecha(valor: date | None) -> str | None:
    return None if valor is None else valor.isoformat()


def _resultado_a_item(resultado: Resultado) -> dict[str, Any]:
    if isinstance(resultado, ResultadoDeTransacciones):
        return {"pedidas": resultado.pedidas, "yaPedidas": resultado.ya_pedidas}
    return {
        "nuevas": resultado.nuevas,
        "yaExistian": resultado.ya_existian,
        "noImportadas": resultado.no_importadas,
        "motivos": list(resultado.motivos),
    }


def _resultado_de_item(valor: Any) -> Resultado:
    if "pedidas" in valor:
        return ResultadoDeTransacciones(
            pedidas=a_entero(valor["pedidas"], "pedidas"),
            ya_pedidas=a_entero(valor["yaPedidas"], "yaPedidas"),
        )
    return ResultadoDeParte(
        nuevas=a_entero(valor["nuevas"], "nuevas"),
        ya_existian=a_entero(valor["yaExistian"], "yaExistian"),
        no_importadas=a_entero(valor["noImportadas"], "noImportadas"),
        motivos=tuple(str(m) for m in valor.get("motivos", [])),
    )


def _resumen_de_item(valor: Any) -> Resumen:
    primera, ultima = valor.get("primeraFecha"), valor.get("ultimaFecha")
    return Resumen(
        format_version=a_entero(valor["formatVersion"], "formatVersion"),
        exportado_en=leer_instante(valor["exportadoEn"]),
        recuento=recuento_de_item(valor["recuento"]),
        primera_fecha=None if primera is None else date.fromisoformat(str(primera)),
        ultima_fecha=None if ultima is None else date.fromisoformat(str(ultima)),
        descartes={
            str(c): Descartes(
                a_entero(d["noValidos"], "noValidos"), tuple(str(m) for m in d["motivos"])
            )
            for c, d in valor["descartes"].items()
        },
    )


def _desde_item(item: dict[str, Any]) -> ImportacionCompleta:
    """Un error solo lleva su clase, nunca valores del ítem (las fechas son datos)."""
    try:
        return ImportacionCompleta(
            id=str(item["id"]),
            estado=Estado(item["estado"]),
            creada_en=leer_instante(item["creadoEn"]),
            resumen=_resumen_de_item(item["resumen"]) if "resumen" in item else None,
            motivo_rechazo=str(item["motivoRechazo"]) if "motivoRechazo" in item else None,
            validada_en=_instante_opcional(item.get("validadaEn")),
            confirmada_en=_instante_opcional(item.get("confirmadaEn")),
            resultados={
                str(c): _resultado_de_item(r) for c, r in (item.get("resultados") or {}).items()
            },
        )
    except (KeyError, TypeError, ValueError) as error:
        raise ItemDePortabilidadCorrupto(
            f"ImportacionCompleta no válida ({type(error).__name__})."
        ) from None


def _instante_opcional(valor: object) -> datetime | None:
    return None if valor is None else leer_instante(valor)
