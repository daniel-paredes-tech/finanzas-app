"""Puertos falsos de importacion, con la misma semántica que los adaptadores reales.

tests/integracion/importacion/ pasa la misma batería por estos falsos y por los de DynamoDB, para
que los falsos no mientan.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime

from contextos.importacion.aplicacion.almacen_de_archivos import (
    ArchivoCambiado,
    ArchivoDemasiadoGrande,
    UrlDeSubida,
)
from contextos.importacion.aplicacion.repositorio_solicitudes import ResultadoDeRegistro
from contextos.importacion.dominio.errores import ImportacionYaExiste, LimiteDeImportaciones
from contextos.importacion.dominio.huella import Huella
from contextos.importacion.dominio.importacion import Estado, Importacion, Informe
from contextos.importacion.dominio.solicitud import SolicitudDeTransaccion

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ID = "3c9d2e1f-5a6b-4c7d-8e9f-0a1b2c3d4e5f"
OTRO_ID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
AHORA = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)


class ImportacionesEnMemoria:
    def __init__(self) -> None:
        self.importaciones: dict[tuple[str, str], Importacion] = {}
        self.cupos: dict[tuple[str, date], int] = {}
        # El archivo (su etag) que procesa cada importación reservada.
        self.etags: dict[tuple[str, str], str] = {}

    def crear_con_cupo(
        self, usuario_id: str, importacion: Importacion, dia: date, limite: int
    ) -> None:
        if (usuario_id, importacion.id) in self.importaciones:
            raise ImportacionYaExiste()
        usadas = self.cupos.get((usuario_id, dia), 0)
        if usadas >= limite:
            raise LimiteDeImportaciones()
        self.cupos[(usuario_id, dia)] = usadas + 1
        self.importaciones[(usuario_id, importacion.id)] = importacion

    def obtener(self, usuario_id: str, id_: str) -> Importacion | None:
        return self.importaciones.get((usuario_id, id_))

    def empezar_proceso(self, usuario_id: str, id_: str, etag: str, ahora: datetime) -> bool:
        actual = self.importaciones.get((usuario_id, id_))
        if actual is None or actual.estado.terminada:
            return False
        if actual.estado is Estado.PROCESANDO and self.etags.get((usuario_id, id_)) != etag:
            return False  # se está procesando otro archivo
        self.importaciones[(usuario_id, id_)] = replace(actual, estado=Estado.PROCESANDO)
        self.etags[(usuario_id, id_)] = etag
        return True

    def terminar(
        self, usuario_id: str, id_: str, estado: Estado, informe: Informe, ahora: datetime
    ) -> None:
        actual = self.importaciones.get((usuario_id, id_))
        if actual is not None and actual.estado is Estado.PROCESANDO:
            self.importaciones[(usuario_id, id_)] = replace(actual, estado=estado, informe=informe)


class SolicitudesEnMemoria:
    def __init__(self) -> None:
        self.solicitudes: dict[tuple[str, str], SolicitudDeTransaccion] = {}

    def registrar(
        self, usuario_id: str, solicitud: SolicitudDeTransaccion, ahora: datetime
    ) -> ResultadoDeRegistro:
        clave = (usuario_id, solicitud.id)
        existente = self.solicitudes.get(clave)
        if existente is None:
            self.solicitudes[clave] = solicitud
            return ResultadoDeRegistro.NUEVA
        if existente.origen_id == solicitud.origen_id:
            return ResultadoDeRegistro.YA_DE_ESTA_IMPORTACION
        return ResultadoDeRegistro.YA_IMPORTADA_ANTES


@dataclass
class _Huella:
    huella: Huella
    eliminada: bool


class HuellasEnMemoria:
    def __init__(self) -> None:
        self.huellas: dict[tuple[str, date, int, str], _Huella] = {}

    def _clave(self, usuario_id: str, huella: Huella) -> tuple[str, date, int, str]:
        return (usuario_id, huella.fecha, huella.importe_con_signo, huella.id_transaccion)

    def registrar(self, usuario_id: str, huella: Huella, ahora: datetime) -> None:
        actual = self.huellas.get(self._clave(usuario_id, huella))
        if actual is None or actual.huella.version_tx < huella.version_tx:
            self.huellas[self._clave(usuario_id, huella)] = _Huella(huella, eliminada=False)

    def marcar_eliminada(
        self, usuario_id: str, huella: Huella, ahora: datetime, expira_en: datetime
    ) -> None:
        actual = self.huellas.get(self._clave(usuario_id, huella))
        if actual is None or actual.huella.version_tx <= huella.version_tx:
            self.huellas[self._clave(usuario_id, huella)] = _Huella(huella, eliminada=True)

    def parecidas(self, usuario_id: str, fecha: date, importe_con_signo: int) -> list[str]:
        return sorted(
            id_tx
            for (u, f, i, id_tx), h in self.huellas.items()
            if (u, f, i) == (usuario_id, fecha, importe_con_signo) and not h.eliminada
        )


class AlmacenEnMemoria:
    def __init__(self) -> None:
        self.archivos: dict[str, bytes] = {}
        self.borrados: list[str] = []

    def url_de_subida(self, clave: str, tamano_maximo: int, ahora: datetime) -> UrlDeSubida:
        return UrlDeSubida(
            url="https://almacen.ejemplo/",
            campos={"key": clave, "tamano": str(tamano_maximo)},
            caduca_en=ahora,
        )

    def leer(self, clave: str, tamano_maximo: int, etag: str) -> bytes | None:
        datos = self.archivos.get(clave)
        if datos is None:
            return None
        if etag_de(datos) != etag:
            raise ArchivoCambiado()
        if len(datos) > tamano_maximo:
            raise ArchivoDemasiadoGrande()
        return datos

    def borrar(self, clave: str) -> None:
        self.archivos.pop(clave, None)
        self.borrados.append(clave)


def etag_de(datos: bytes) -> str:
    """Como S3 con una subida de una sola parte: el MD5 del contenido, en hexadecimal."""
    return hashlib.md5(datos, usedforsecurity=False).hexdigest()
