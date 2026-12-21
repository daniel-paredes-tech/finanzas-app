"""Puertos falsos de portabilidad: son la **definición** de los puertos de `aplicacion/`.

Cada método tiene la semántica del adaptador real (escrituras condicionales, "el primero gana").
`tests/integracion/portabilidad/` pasa los mismos contratos de comportamiento por los adaptadores
de DynamoDB y S3, para que estos falsos no mientan.

Puertos (todos en `contextos/portabilidad/aplicacion/`), con los métodos que se usan aquí:
- `RepositorioDeExportaciones`: `crear_con_cupo`, `obtener`, `marcar_lista`, `marcar_fallida`.
- `RepositorioDeImportaciones`: `crear_con_cupo`, `obtener`, `empezar_validacion`,
  `dejar_borrador`, `rechazar`, `confirmar`, `guardar_resultado`, `completar`.
- `RepositorioDeSolicitudes`: `registrar` (el outbox `PORTSOLTX#`).
- `AlmacenDePortabilidad` (S3): URLs firmadas y lectura, escritura y borrado de cada objeto.
- `Reloj`: un `Callable[[], datetime]` (como en los demás contextos).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from tests.unit.portabilidad.fabricas import aplicacion, dominio


def etag_de(datos: bytes) -> str:
    """Como S3 con una subida de una sola parte: el MD5 del contenido, en hexadecimal."""
    return hashlib.md5(datos, usedforsecurity=False).hexdigest()


class RelojFalso:
    def __init__(self, ahora: datetime) -> None:
        self.ahora = ahora

    def __call__(self) -> datetime:
        return self.ahora


class ExportacionesEnMemoria:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], Any] = {}
        self.cupos: dict[tuple[str, date], int] = {}
        # Simula a la otra montadora, que ya ganó la transición.
        self.perder_la_carrera = False
        self.escrituras = 0

    def crear_con_cupo(self, usuario_id: str, exportacion: Any, dia: date, limite: int) -> None:
        errores = dominio("errores")
        if (usuario_id, exportacion.id) in self.items:
            raise errores.ExportacionYaExiste()
        usadas = self.cupos.get((usuario_id, dia), 0)
        if usadas >= limite:
            raise errores.CupoAgotado()
        self.cupos[(usuario_id, dia)] = usadas + 1
        self.items[(usuario_id, exportacion.id)] = exportacion
        self.escrituras += 1

    def obtener(self, usuario_id: str, id_: str) -> Any | None:
        return self.items.get((usuario_id, id_))

    def marcar_lista(
        self, usuario_id: str, id_: str, ahora: datetime, recuento: Any, tamano_bytes: int
    ) -> bool:
        actual = self.items.get((usuario_id, id_))
        if self.perder_la_carrera or actual is None:
            return False
        estado = dominio("exportacion").Estado
        if actual.estado is not estado.PREPARANDO:
            return False
        self.items[(usuario_id, id_)] = actual.marcar_lista(ahora, recuento, tamano_bytes)
        self.escrituras += 1
        return True

    def marcar_fallida(self, usuario_id: str, id_: str, motivo: str) -> bool:
        actual = self.items.get((usuario_id, id_))
        if self.perder_la_carrera or actual is None:
            return False
        if actual.estado is not dominio("exportacion").Estado.PREPARANDO:
            return False
        self.items[(usuario_id, id_)] = actual.marcar_fallida(motivo)
        self.escrituras += 1
        return True


class ImportacionesEnMemoria:
    def __init__(self) -> None:
        self.items: dict[tuple[str, str], Any] = {}
        self.cupos: dict[tuple[str, date], int] = {}
        self.etags: dict[tuple[str, str], str] = {}
        self.perder_la_carrera = False
        self.escrituras = 0

    def crear_con_cupo(self, usuario_id: str, importacion: Any, dia: date, limite: int) -> None:
        errores = dominio("errores")
        if (usuario_id, importacion.id) in self.items:
            raise errores.ImportacionYaExiste()
        usadas = self.cupos.get((usuario_id, dia), 0)
        if usadas >= limite:
            raise errores.CupoAgotado()
        self.cupos[(usuario_id, dia)] = usadas + 1
        self.items[(usuario_id, importacion.id)] = importacion
        self.escrituras += 1

    def obtener(self, usuario_id: str, id_: str) -> Any | None:
        return self.items.get((usuario_id, id_))

    def _cambiar(self, usuario_id: str, id_: str, desde: tuple[Any, ...], nuevo: Any) -> bool:
        actual = self.items.get((usuario_id, id_))
        if self.perder_la_carrera or actual is None or actual.estado not in desde:
            return False
        self.items[(usuario_id, id_)] = nuevo(actual)
        self.escrituras += 1
        return True

    def empezar_validacion(self, usuario_id: str, id_: str, etag: str, ahora: datetime) -> bool:
        estado = dominio("importacion_completa").Estado
        actual = self.items.get((usuario_id, id_))
        if actual is None:
            return False
        if actual.estado is estado.VALIDANDO and self.etags.get((usuario_id, id_)) != etag:
            return False  # se está validando otro archivo
        hecho = self._cambiar(
            usuario_id, id_, (estado.ESPERANDO_ARCHIVO, estado.VALIDANDO), lambda i: i.validando()
        )
        if hecho:
            self.etags[(usuario_id, id_)] = etag
        return hecho

    def dejar_borrador(self, usuario_id: str, id_: str, resumen: Any, ahora: datetime) -> bool:
        estado = dominio("importacion_completa").Estado
        return self._cambiar(
            usuario_id, id_, (estado.VALIDANDO,), lambda i: i.a_borrador(resumen, ahora)
        )

    def rechazar(self, usuario_id: str, id_: str, motivo: str) -> bool:
        estado = dominio("importacion_completa").Estado
        return self._cambiar(usuario_id, id_, (estado.VALIDANDO,), lambda i: i.rechazar(motivo))

    def confirmar(self, usuario_id: str, id_: str, ahora: datetime) -> bool:
        estado = dominio("importacion_completa").Estado
        actual = self.items.get((usuario_id, id_))
        if actual is None or actual.estado is not estado.BORRADOR:
            return False
        if ahora >= actual.confirmable_hasta:
            return False
        return self._cambiar(usuario_id, id_, (estado.BORRADOR,), lambda i: i.confirmar(ahora))

    def guardar_resultado(self, usuario_id: str, id_: str, contexto: str, resultado: Any) -> bool:
        actual = self.items.get((usuario_id, id_))
        if actual is None or contexto in actual.resultados:
            return False  # el primero gana
        self.items[(usuario_id, id_)] = actual.con_resultado(contexto, resultado)
        self.escrituras += 1
        return True

    def completar(self, usuario_id: str, id_: str) -> bool:
        estado = dominio("importacion_completa").Estado
        return self._cambiar(usuario_id, id_, (estado.CONFIRMADA,), lambda i: i.completar())


class SolicitudesEnMemoria:
    """El outbox `PORTSOLTX#`. `registrar` devuelve un valor de
    `aplicacion.repositorio_solicitudes.ResultadoDeRegistro`: `NUEVA`, `YA_DE_ESTA_IMPORTACION`
    (un reintento de la misma importación) o `YA_PEDIDA_ANTES` (de otra importación)."""

    def __init__(self) -> None:
        self.solicitudes: dict[tuple[str, str], dict[str, Any]] = {}
        self.importaciones: dict[tuple[str, str], str] = {}

    def registrar(
        self, usuario_id: str, solicitud: dict[str, Any], id_importacion: str, ahora: datetime
    ) -> Any:
        resultado = aplicacion("repositorio_solicitudes").ResultadoDeRegistro
        clave = (usuario_id, solicitud["id"])
        if clave not in self.solicitudes:
            self.solicitudes[clave] = solicitud
            self.importaciones[clave] = id_importacion
            return resultado.NUEVA
        if self.importaciones[clave] == id_importacion:
            return resultado.YA_DE_ESTA_IMPORTACION
        return resultado.YA_PEDIDA_ANTES


@dataclass(frozen=True)
class UrlFirmada:
    url: str
    caduca_en: datetime
    campos: dict[str, str] | None = None


class AlmacenEnMemoria:
    def __init__(self) -> None:
        self.partes_exportadas: dict[tuple[str, str, str], bytes] = {}
        self.zips: dict[tuple[str, str], bytes] = {}
        self.subidas: dict[tuple[str, str], bytes] = {}
        self.partes_importadas: dict[tuple[str, str, str], bytes] = {}
        self.resultados: dict[tuple[str, str, str], bytes] = {}
        self.borrados: list[str] = []
        self.lecturas: list[str] = []
        self.subida_demasiado_grande = False

    # --- Exportar ---
    def partes_presentes(self, usuario_id: str, id_: str) -> frozenset[str]:
        self.lecturas.append("listar")
        return frozenset(c for (u, i, c) in self.partes_exportadas if (u, i) == (usuario_id, id_))

    def leer_parte_exportada(self, usuario_id: str, id_: str, contexto: str) -> bytes | None:
        self.lecturas.append(f"parte:{contexto}")
        return self.partes_exportadas.get((usuario_id, id_, contexto))

    def escribir_zip(self, usuario_id: str, id_: str, contenido: bytes) -> None:
        self.zips[(usuario_id, id_)] = contenido

    def borrar_partes_exportadas(self, usuario_id: str, id_: str) -> None:
        self.borrados.append("partes-exportadas")
        for clave in [k for k in self.partes_exportadas if k[:2] == (usuario_id, id_)]:
            del self.partes_exportadas[clave]

    def url_de_descarga(self, usuario_id: str, id_: str, ahora: datetime) -> UrlFirmada:
        return UrlFirmada(f"https://almacen.ejemplo/{id_}", ahora + timedelta(minutes=15))

    # --- Importar ---
    def url_de_subida(
        self, usuario_id: str, id_: str, tamano_maximo: int, ahora: datetime
    ) -> UrlFirmada:
        campos = {"key": f"{usuario_id}/importaciones/{id_}/archivo.subida.zip"}
        return UrlFirmada("https://almacen.ejemplo/", ahora + timedelta(minutes=5), campos)

    def leer_subida(self, usuario_id: str, id_: str, etag: str, tamano_maximo: int) -> bytes | None:
        self.lecturas.append("subida")
        datos = self.subidas.get((usuario_id, id_))
        if datos is None:
            return None
        if self.subida_demasiado_grande:
            raise _error_de_almacen("ArchivoDemasiadoGrande")
        if etag_de(datos) != etag:
            raise _error_de_almacen("ArchivoCambiado")
        return datos

    def borrar_subida(self, usuario_id: str, id_: str) -> None:
        self.borrados.append("subida")
        self.subidas.pop((usuario_id, id_), None)

    def escribir_parte_importada(
        self, usuario_id: str, id_: str, contexto: str, contenido: bytes
    ) -> None:
        self.partes_importadas[(usuario_id, id_, contexto)] = contenido

    def leer_parte_importada(self, usuario_id: str, id_: str, contexto: str) -> bytes | None:
        return self.partes_importadas.get((usuario_id, id_, contexto))

    def leer_resultado(self, usuario_id: str, id_: str, contexto: str) -> bytes | None:
        return self.resultados.get((usuario_id, id_, contexto))

    def borrar_partes_importadas(self, usuario_id: str, id_: str) -> None:
        self.borrados.append("partes-importadas")
        for clave in [k for k in self.partes_importadas if k[:2] == (usuario_id, id_)]:
            del self.partes_importadas[clave]


def _error_de_almacen(nombre: str) -> Exception:
    """`ArchivoCambiado` o `ArchivoDemasiadoGrande`, de `aplicacion.almacen_de_portabilidad`."""
    clase: type[Exception] = getattr(aplicacion("almacen_de_portabilidad"), nombre)
    return clase()


def parte_exportada(contexto: str, elementos: list[dict[str, Any]]) -> bytes:
    return json.dumps({"formatVersion": 1, contexto: elementos}).encode("utf-8")


def con_resultado(importacion: Any, contexto: str, **valores: int) -> Any:
    resultados = dominio("resultados")
    if contexto == "transacciones":
        return importacion.con_resultado(contexto, resultados.ResultadoDeTransacciones(**valores))
    return importacion.con_resultado(contexto, resultados.ResultadoDeParte(**valores))


__all__ = [
    "AlmacenEnMemoria",
    "ExportacionesEnMemoria",
    "ImportacionesEnMemoria",
    "RelojFalso",
    "SolicitudesEnMemoria",
    "etag_de",
    "parte_exportada",
]
