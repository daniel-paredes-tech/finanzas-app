"""Adaptador: las copias de los resúmenes mensuales en `finanzas-datos` (ADR 0026, D1 y D2).

Un ítem por persona y mes (schemaVersion 1):
    PK = USER#<usuario>, SK = RESUMENIACOPIA#<YYYY-MM>
    GSI1PK = RESUMENIAMES#<YYYY-MM>, GSI1SK = USER#<usuario>   (D2: a quién escribir)
    tipoEntidad = CopiaResumenMensual, schemaVersion, creadoEn, actualizadoEn, expiraEn
    versionResumen, mes, ingresos, gastos, fijos, variables, porCategoria (solo de gasto),
    tasaAhorroPuntosBasicos (o NULL), numTransacciones

- `guardar`: `UpdateItem` con `attribute_not_exists(PK) OR versionResumen < :v`. Un evento
  repetido o atrasado no cambia nada; `creadoEn` se conserva (`if_not_exists`).
- No es editable desde la API (sin `version`) y su `tipoEntidad` no está en el filtro del
  stream: no produce eventos.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

from boto3.dynamodb.types import TypeDeserializer
from botocore.exceptions import ClientError

from compartido.enteros import a_entero
from compartido.mes import Mes
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.resumen_ia.aplicacion.reloj import Reloj
from contextos.resumen_ia.dominio.categoria_gasto import CategoriaGasto
from contextos.resumen_ia.dominio.cifras_del_mes import CifrasDelMes
from contextos.resumen_ia.infraestructura.caducidad import expira_en

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient

TIPO_ENTIDAD = "CopiaResumenMensual"
CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=1, pasos={})
PREFIJO_SK = "RESUMENIACOPIA#"
PREFIJO_GSI = "RESUMENIAMES#"
_FORMATO_INSTANTE = "%Y-%m-%dT%H:%M:%SZ"
# Lo que se lee de una copia, y nada más: si un fallo de código apuntara a otro ítem de la
# persona (un `TX#`), no se leerían su nota ni su importe (revisión de seguridad, R2).
_ATRIBUTOS_LEIDOS = (
    "SK",
    "tipoEntidad",
    "schemaVersion",
    "mes",
    "ingresos",
    "gastos",
    "fijos",
    "variables",
    "porCategoria",
    "tasaAhorroPuntosBasicos",
    "numTransacciones",
)
_PROYECCION = ", ".join(f"#a{n}" for n in range(len(_ATRIBUTOS_LEIDOS)))
_NOMBRES = {f"#a{n}": nombre for n, nombre in enumerate(_ATRIBUTOS_LEIDOS)}
_deserializador = TypeDeserializer()


class CopiaCorrupta(Exception):
    """El ítem guardado no es una copia válida. Sin el contenido del ítem (importes)."""


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def sk(mes: Mes) -> str:
    return f"{PREFIJO_SK}{mes}"


class CopiasDeResumenDynamoDB:
    def __init__(
        self,
        cliente: DynamoDBClient,
        nombre_tabla: str,
        reloj: Reloj,
        tamano_de_pagina: int = 100,
    ) -> None:
        self._cliente = cliente
        self._tabla = nombre_tabla
        self._reloj = reloj
        self._tamano_de_pagina = tamano_de_pagina

    def guardar(self, usuario_id: str, cifras: CifrasDelMes, version_resumen: int) -> bool:
        ahora = self._reloj().strftime(_FORMATO_INSTANTE)
        tasa = cifras.tasa_ahorro_puntos_basicos
        try:
            self._cliente.update_item(
                TableName=self._tabla,
                Key={"PK": {"S": pk(usuario_id)}, "SK": {"S": sk(cifras.mes)}},
                UpdateExpression=(
                    "SET GSI1PK = :gsi1pk, GSI1SK = :gsi1sk, tipoEntidad = :tipo, "
                    "schemaVersion = :esquema, creadoEn = if_not_exists(creadoEn, :ahora), "
                    "actualizadoEn = :ahora, expiraEn = :expira, versionResumen = :v, "
                    "mes = :mes, ingresos = :ingresos, gastos = :gastos, fijos = :fijos, "
                    "variables = :variables, porCategoria = :porCategoria, "
                    "tasaAhorroPuntosBasicos = :tasa, numTransacciones = :num"
                ),
                ConditionExpression="attribute_not_exists(PK) OR versionResumen < :v",
                ExpressionAttributeValues={
                    ":gsi1pk": {"S": f"{PREFIJO_GSI}{cifras.mes}"},
                    ":gsi1sk": {"S": pk(usuario_id)},
                    ":tipo": {"S": CADENA.tipo_entidad},
                    ":esquema": {"N": str(CADENA.version_actual)},
                    ":ahora": {"S": ahora},
                    ":expira": {"N": str(expira_en(cifras.mes))},
                    ":v": {"N": str(version_resumen)},
                    ":mes": {"S": str(cifras.mes)},
                    ":ingresos": {"N": str(cifras.ingresos)},
                    ":gastos": {"N": str(cifras.gastos)},
                    ":fijos": {"N": str(cifras.fijos)},
                    ":variables": {"N": str(cifras.variables)},
                    ":porCategoria": {
                        "M": {
                            categoria.value: {"N": str(centimos)}
                            for categoria, centimos in cifras.gasto_por_categoria.items()
                        }
                    },
                    ":tasa": {"NULL": True} if tasa is None else {"N": str(tasa)},
                    ":num": {"N": str(cifras.num_transacciones)},
                },
            )
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException":
                return False
            raise
        return True

    def obtener(self, usuario_id: str, mes: Mes) -> CifrasDelMes | None:
        respuesta = self._cliente.get_item(
            TableName=self._tabla,
            Key={"PK": {"S": pk(usuario_id)}, "SK": {"S": sk(mes)}},
            ProjectionExpression=_PROYECCION,
            ExpressionAttributeNames=_NOMBRES,
            ConsistentRead=True,
        )
        if "Item" not in respuesta:
            return None
        item = {k: _deserializador.deserialize(v) for k, v in respuesta["Item"].items()}
        return _desde_item(item, mes)

    def usuarios_del_mes(self, mes: Mes) -> Iterator[str]:
        parametros: dict[str, Any] = {
            "TableName": self._tabla,
            "IndexName": "GSI1",
            "KeyConditionExpression": "GSI1PK = :pk",
            "ExpressionAttributeValues": {":pk": {"S": f"{PREFIJO_GSI}{mes}"}},
            "ProjectionExpression": "GSI1SK",
            "Limit": self._tamano_de_pagina,
        }
        while True:
            pagina = self._cliente.query(**parametros)
            for item in pagina.get("Items", []):
                yield item["GSI1SK"]["S"].removeprefix("USER#")
            if "LastEvaluatedKey" not in pagina:
                return
            parametros["ExclusiveStartKey"] = pagina["LastEvaluatedKey"]


def _desde_item(item: dict[str, Any], mes: Mes) -> CifrasDelMes:
    try:
        actual = CADENA.actualizar(item)
        if actual["SK"] != sk(mes) or actual["mes"] != str(mes):
            raise ValueError("La SK no coincide con el mes.")
        tasa = actual["tasaAhorroPuntosBasicos"]
        return CifrasDelMes(
            mes=mes,
            ingresos=a_entero(actual["ingresos"], "ingresos"),
            gastos=a_entero(actual["gastos"], "gastos"),
            fijos=a_entero(actual["fijos"], "fijos"),
            variables=a_entero(actual["variables"], "variables"),
            gasto_por_categoria={
                CategoriaGasto(categoria): a_entero(centimos, "porCategoria")
                for categoria, centimos in actual["porCategoria"].items()
            },
            tasa_ahorro_puntos_basicos=None if tasa is None else a_entero(tasa, "tasa"),
            num_transacciones=a_entero(actual["numTransacciones"], "numTransacciones"),
        )
    except (KeyError, TypeError, ValueError, AttributeError, ErrorDeUpcasters) as error:
        raise CopiaCorrupta(f"Copia de resumen no válida ({type(error).__name__}).") from None
