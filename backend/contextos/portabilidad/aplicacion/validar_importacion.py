"""Caso de uso: comprobar el ZIP subido y dejar la importación lista para confirmar (plan 3.2).

1. Reserva la importación para **esa versión** de la subida (su ETag, como el ADR 0020, S-B1):
   una notificación repetida tras terminar, otra subida mientras se valida la primera o una
   importación que no existe no hacen nada.
2. Lee esa versión (como mucho 5 MB), abre el ZIP con el lector seguro y valida `datos.json`.
3. Si vale: escribe las cuatro partes `.import.json` (también vacías) y pasa a BORRADOR con el
   resumen. Si no: RECHAZADA con un motivo fijo, sin datos del archivo.
4. Borra la subida en los dos casos.
"""

from __future__ import annotations

import json

from contextos.portabilidad.aplicacion.almacen_de_portabilidad import (
    AlmacenDePortabilidad,
    ArchivoCambiado,
    ArchivoDemasiadoGrande,
)
from contextos.portabilidad.aplicacion.reloj import Reloj
from contextos.portabilidad.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.portabilidad.dominio.archivo import ArchivoValido, validar_archivo
from contextos.portabilidad.dominio.errores import ArchivoNoValido
from contextos.portabilidad.dominio.importacion_completa import TAMANO_MAXIMO_BYTES
from contextos.portabilidad.dominio.lector_zip import leer_datos
from contextos.portabilidad.dominio.partes import PARTES

MOTIVO_GRANDE = "El archivo pasa de 5 MB."
MOTIVO_CAMBIADO = "El archivo cambió mientras se comprobaba. Vuelve a importarlo."
MOTIVO_SIN_ARCHIVO = "No se ha recibido el archivo. Vuelve a importarlo."


class ValidarImportacion:
    def __init__(
        self,
        importaciones: RepositorioDeImportaciones,
        almacen: AlmacenDePortabilidad,
        reloj: Reloj,
    ) -> None:
        self._importaciones = importaciones
        self._almacen = almacen
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_: str, etag: str) -> None:
        ahora = self._reloj()
        if not self._importaciones.empezar_validacion(usuario_id, id_, etag, ahora):
            return
        try:
            archivo = self._archivo(usuario_id, id_, etag)
        except ArchivoNoValido as rechazo:
            self._importaciones.rechazar(usuario_id, id_, rechazo.motivo)
        else:
            for contexto in PARTES:
                contenido = json.dumps(archivo.parte(contexto), ensure_ascii=False)
                self._almacen.escribir_parte_importada(
                    usuario_id, id_, contexto, contenido.encode("utf-8")
                )
            self._importaciones.dejar_borrador(usuario_id, id_, archivo.resumen(), self._reloj())
        self._almacen.borrar_subida(usuario_id, id_)

    def _archivo(self, usuario_id: str, id_: str, etag: str) -> ArchivoValido:
        try:
            contenido = self._almacen.leer_subida(usuario_id, id_, etag, TAMANO_MAXIMO_BYTES)
        except ArchivoDemasiadoGrande:
            raise ArchivoNoValido(MOTIVO_GRANDE) from None
        except ArchivoCambiado:
            raise ArchivoNoValido(MOTIVO_CAMBIADO) from None
        if contenido is None:
            raise ArchivoNoValido(MOTIVO_SIN_ARCHIVO)
        return validar_archivo(leer_datos(contenido), self._reloj())
