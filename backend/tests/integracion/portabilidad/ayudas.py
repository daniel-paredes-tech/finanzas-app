"""Piezas comunes de los tests de integración de portabilidad (mejora 05, ADR 0036).

`Entorno` junta, dentro del mismo moto, todo lo que en AWS son piezas separadas: la API, la
Lambda que atiende las notificaciones de S3, la que atiende `ImportacionConfirmada`, las cuatro
Lambdas de las partes y la de solicitudes de transacciones. Las notificaciones de S3 y los eventos
del bus los hace el test a mano (moto no los entrega): son los mismos que entregaría AWS.
"""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime
from types import ModuleType
from typing import Any

from mypy_boto3_dynamodb.client import DynamoDBClient
from mypy_boto3_dynamodb.service_resource import Table
from mypy_boto3_s3.client import S3Client

from compartido.eventos import TipoDeCambio
from compartido.mes import Mes
from contextos.plantillas.dominio.datos_plantilla import DatosPlantilla
from contextos.plantillas.dominio.plantilla import Plantilla
from contextos.plantillas.infraestructura.repositorio_dynamodb import (
    RepositorioDePlantillasDynamoDB,
)
from contextos.portabilidad.dominio.exportacion import Exportacion
from contextos.portabilidad.dominio.importacion_completa import ImportacionCompleta
from contextos.portabilidad.dominio.recuento import Recuento
from contextos.portabilidad.dominio.resumen import Resumen
from contextos.portabilidad.infraestructura.repositorio_exportaciones_dynamodb import (
    RepositorioDeExportacionesDynamoDB,
)
from contextos.portabilidad.infraestructura.repositorio_importaciones_dynamodb import (
    RepositorioDeImportacionesDynamoDB,
)
from contextos.portabilidad.publicacion.traductor import traducir
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.presupuesto import Presupuesto
from contextos.presupuestos.infraestructura.repositorio_dynamodb import (
    RepositorioDePresupuestosDynamoDB,
)
from contextos.recurrentes.dominio.datos_recurrente import DatosRecurrente
from contextos.recurrentes.dominio.recurrente import Recurrente
from contextos.recurrentes.infraestructura.repositorio_dynamodb import (
    RepositorioDeRecurrentesDynamoDB,
)
from tests.integracion.eventos_http import USUARIO, Respuesta, evento
from tests.integracion.portabilidad.conftest import BUCKET

OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
ID_2 = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
ID_3 = "5d6e7f80-1a2b-4c3d-9e4f-5a6b7c8d9e0f"
PARTES = ("transacciones", "plantillas", "presupuestos", "recurrentes")
AHORA = datetime(2026, 12, 20, 10, 0, 0, tzinfo=UTC)
HOY = date(2026, 12, 20)
LIMITE = 3
FUENTE = "finanzas.portabilidad"


@dataclass
class ContextoFalso:
    """Lo mínimo de LambdaContext que usan Logger y la idempotencia."""

    function_name: str = "finanzas-portabilidad-prueba"
    memory_limit_in_mb: int = 256
    invoked_function_arn: str = (
        "arn:aws:lambda:eu-south-2:123456789012:function:finanzas-portabilidad-prueba"
    )
    aws_request_id: str = "00000000-0000-4000-8000-000000000000"

    def get_remaining_time_in_millis(self) -> int:
        return 10_000


def ahora_real() -> datetime:
    """El reloj de los handlers es el del sistema: las siembras que dependen de plazos lo usan."""
    return datetime.now(UTC).replace(microsecond=0)


RESUMEN = Resumen(
    format_version=1,
    exportado_en=datetime(2026, 12, 20, 9, 0, 0, tzinfo=UTC),
    recuento=Recuento(2, 1, 1, 1),
    primera_fecha=date(2026, 11, 28),
    ultima_fecha=date(2026, 12, 3),
)


def clave_de_parte(usuario: str, id_: str, contexto: str) -> str:
    return f"{usuario}/exportaciones/{id_}/{contexto}.parte.json"


def clave_de_subida(usuario: str, id_: str) -> str:
    return f"{usuario}/importaciones/{id_}/archivo.subida.zip"


def clave_de_parte_importada(usuario: str, id_: str, contexto: str) -> str:
    return f"{usuario}/importaciones/{id_}/{contexto}.import.json"


def clave_de_resultado(usuario: str, id_: str, contexto: str) -> str:
    return f"{usuario}/importaciones/{id_}/{contexto}.resultado.json"


def clave_del_zip(usuario: str, id_: str) -> str:
    return f"{usuario}/exportaciones/{id_}/mis-datos-finanzas.zip"


def evento_s3(clave: str, etag: str | None = None, *, codificada: bool = False) -> dict[str, Any]:
    """La notificación de S3 de un objeto nuevo; S3 codifica la clave como una URL."""
    objeto: dict[str, Any] = {"key": clave.replace("/", "%2F") if codificada else clave}
    if etag is not None:
        objeto["eTag"] = etag
    return {"Records": [{"eventSource": "aws:s3", "s3": {"object": objeto}}]}


def evento_de_bus(traducido: Any, id_evento: str = "e-1") -> dict[str, Any]:
    """El evento de EventBridge que el publicador emite a partir del `EventoTraducido`."""
    return {
        "id": "53dc4d37-cffa-4f76-80c9-8b7d4a4d2eaa",
        "detail-type": traducido.nombre,
        "source": traducido.fuente,
        "detail": {
            "version": traducido.version,
            "idEvento": id_evento,
            "ocurridoEn": "2026-12-20T10:00:01Z",
            "correlationId": traducido.correlation_id,
            "usuarioId": traducido.usuario_id,
            **traducido.datos,
        },
    }


def zip_con(datos: dict[str, Any]) -> bytes:
    """Un ZIP con solo `datos.json`, como el que la persona sube."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("datos.json", json.dumps(datos))
    return buffer.getvalue()


@dataclass
class Entorno:
    tabla: Table
    dynamodb: DynamoDBClient
    s3: S3Client
    modulos: dict[str, ModuleType]

    # --- Las entradas, como las invocaría AWS ---

    def api(self, metodo: str, ruta: str, **opciones: Any) -> Respuesta:
        crudo = self.modulos["api"].handler(evento(metodo, ruta, **opciones), ContextoFalso())
        return Respuesta.de(crudo)

    def notificar(self, clave: str, etag: str | None = None, **opciones: Any) -> None:
        self.modulos["archivos"].handler(evento_s3(clave, etag, **opciones), ContextoFalso())

    def bus_de_portabilidad(self, evento_del_bus: dict[str, Any]) -> None:
        self.modulos["eventos"].handler(evento_del_bus, ContextoFalso())

    def bus_de_contexto(self, contexto: str, evento_del_bus: dict[str, Any]) -> None:
        self.modulos[contexto].handler(evento_del_bus, ContextoFalso())

    def solicitar(self, *eventos_del_bus: dict[str, Any]) -> dict[str, Any]:
        lote = {
            "Records": [
                {"messageId": f"m-{i}", "body": json.dumps(e), "eventSource": "aws:sqs"}
                for i, e in enumerate(eventos_del_bus)
            ]
        }
        respuesta: dict[str, Any] = self.modulos["solicitudes"].handler(lote, ContextoFalso())
        return respuesta

    # --- Lo que ve el test ---

    def item(self, usuario: str, sk: str) -> dict[str, Any] | None:
        respuesta: Any = self.tabla.get_item(Key={"PK": f"USER#{usuario}", "SK": sk})
        item: dict[str, Any] | None = respuesta.get("Item")
        return item

    def items(self, usuario: str, prefijo: str) -> list[dict[str, Any]]:
        pagina: Any = self.tabla.scan()
        return [
            i
            for i in pagina["Items"]
            if i["PK"] == f"USER#{usuario}" and str(i["SK"]).startswith(prefijo)
        ]

    def claves(self, prefijo: str = "") -> list[str]:
        respuesta = self.s3.list_objects_v2(Bucket=BUCKET, Prefix=prefijo)
        return sorted(str(o["Key"]) for o in respuesta.get("Contents", []))

    def objeto(self, clave: str) -> bytes:
        return self.s3.get_object(Bucket=BUCKET, Key=clave)["Body"].read()

    def subir(self, usuario: str, id_: str, contenido: bytes) -> str:
        """Pone la subida y devuelve su ETag sin comillas (como el evento de S3)."""
        respuesta = self.s3.put_object(
            Bucket=BUCKET,
            Key=clave_de_subida(usuario, id_),
            Body=contenido,
            ContentType="application/zip",
        )
        return str(respuesta["ETag"]).strip('"')

    def publicar(
        self, tipo: TipoDeCambio, nueva: Any, vieja: Any, id_evento: str = "e-1"
    ) -> dict[str, Any] | None:
        """Lo que el publicador haría con un cambio del stream: el evento, o None."""
        traducido = traducir(tipo, nueva, vieja)
        return None if traducido is None else evento_de_bus(traducido, id_evento)

    # --- Siembras: datos que la persona ya tiene en su cuenta ---

    def exportaciones(self) -> RepositorioDeExportacionesDynamoDB:
        return RepositorioDeExportacionesDynamoDB(self.dynamodb, self.tabla.name)

    def importaciones(self) -> RepositorioDeImportacionesDynamoDB:
        return RepositorioDeImportacionesDynamoDB(self.dynamodb, self.tabla.name)

    def sembrar_exportacion(self, usuario: str = USUARIO, id_: str = ID) -> None:
        ahora = ahora_real()
        self.exportaciones().crear_con_cupo(usuario, Exportacion.nueva(id_, ahora), ahora.date(), 9)

    def sembrar_importacion(self, estado: str, usuario: str = USUARIO, id_: str = ID) -> None:
        """Una importación llegada a ESPERANDO_ARCHIVO, BORRADOR o CONFIRMADA."""
        ahora = ahora_real()
        repo = self.importaciones()
        repo.crear_con_cupo(usuario, ImportacionCompleta.nueva(id_, ahora), ahora.date(), 9)
        if estado == "ESPERANDO_ARCHIVO":
            return
        repo.empezar_validacion(usuario, id_, "etag-sembrado", ahora)
        repo.dejar_borrador(usuario, id_, RESUMEN, ahora)
        if estado == "CONFIRMADA":
            assert repo.confirmar(usuario, id_, ahora)

    def sembrar_plantilla(self, usuario: str, elemento: dict[str, Any]) -> None:
        datos = DatosPlantilla.desde_valores(
            nombre=elemento.get("nombre"),
            tipo=elemento.get("tipo"),
            importe_centimos=elemento.get("importeCentimos"),
            categoria=elemento.get("categoria"),
            metodo_pago=elemento.get("metodoPago"),
            naturaleza_gasto=elemento.get("naturalezaGasto"),
            etiquetas=elemento.get("etiquetas"),
            orden=elemento.get("orden"),
        )
        repo = RepositorioDePlantillasDynamoDB(self.dynamodb, self.tabla.name)
        repo.crear(usuario, Plantilla.crear(str(elemento["id"]), datos, ahora_real()))

    def sembrar_presupuesto(self, usuario: str, elemento: dict[str, Any]) -> None:
        categoria = CategoriaGasto.desde_texto(elemento["categoria"])
        assert categoria is not None
        presupuesto = Presupuesto.crear(categoria, elemento["limiteMensualCentimos"], ahora_real())
        RepositorioDePresupuestosDynamoDB(self.dynamodb, self.tabla.name).crear(
            usuario, presupuesto
        )

    def sembrar_recurrente(self, usuario: str, elemento: dict[str, Any]) -> None:
        datos = DatosRecurrente.desde_valores(
            nombre=elemento.get("nombre"),
            tipo=elemento.get("tipo"),
            importe_centimos=elemento.get("importeCentimos"),
            categoria=elemento.get("categoria"),
            metodo_pago=elemento.get("metodoPago"),
            naturaleza_gasto=elemento.get("naturalezaGasto"),
            dia_del_mes=elemento.get("diaDelMes"),
            activo=elemento.get("activo"),
            etiquetas=elemento.get("etiquetas"),
        )
        mes, fecha = elemento.get("ultimoMesGenerado"), elemento.get("fechaGenerada")
        recurrente = Recurrente(
            id=str(elemento["id"]),
            datos=datos,
            ultimo_mes_generado=None if mes is None else Mes.desde_texto(mes),
            ultima_fecha_generada=None if fecha is None else date.fromisoformat(fecha),
            version=1,
            creado_en=ahora_real(),
            actualizado_en=ahora_real(),
        )
        RepositorioDeRecurrentesDynamoDB(self.dynamodb, self.tabla.name).crear(usuario, recurrente)

    def sembrar_transacciones(self, usuario: str, transacciones: list[dict[str, Any]]) -> None:
        """Como si la persona ya las tuviera: por el mismo camino que las crea portabilidad."""
        eventos = [
            {
                "id": "53dc4d37-cffa-4f76-80c9-8b7d4a4d2eaa",
                "detail-type": "TransaccionSolicitada",
                "source": FUENTE,
                "detail": {
                    "version": 1,
                    "idEvento": f"sembrada-{n}",
                    "ocurridoEn": "2026-12-20T10:00:01Z",
                    "correlationId": "siembra",
                    "usuarioId": usuario,
                    "solicitud": transaccion,
                },
            }
            for n, transaccion in enumerate(transacciones)
        ]
        assert self.solicitar(*eventos) == {"batchItemFailures": []}
