"""Caso de uso: empezar una importación y dar la URL donde subir el ZIP (plan 3.2).

La importación y su cupo diario (D6) se crean juntos, como en `PedirExportacion`. La URL es una
presigned POST que solo puede escribir la subida de esta importación, de como mucho 5 MB.
"""

from __future__ import annotations

from compartido.cupo import VentanaDeCupo
from contextos.portabilidad.aplicacion.almacen_de_portabilidad import (
    AlmacenDePortabilidad,
    UrlFirmada,
)
from contextos.portabilidad.aplicacion.reloj import Reloj
from contextos.portabilidad.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.portabilidad.dominio.errores import CupoAgotado
from contextos.portabilidad.dominio.importacion_completa import (
    TAMANO_MAXIMO_BYTES,
    ImportacionCompleta,
)

LIMITE_DIARIO = 3


class PedirUrlDeSubida:
    def __init__(
        self,
        importaciones: RepositorioDeImportaciones,
        almacen: AlmacenDePortabilidad,
        reloj: Reloj,
        limite_diario: int = LIMITE_DIARIO,
    ) -> None:
        self._importaciones = importaciones
        self._almacen = almacen
        self._reloj = reloj
        self._limite = limite_diario

    def ejecutar(self, usuario_id: str, id_: str) -> tuple[ImportacionCompleta, UrlFirmada]:
        ahora = self._reloj()
        importacion = ImportacionCompleta.nueva(id_, ahora)
        ventana = VentanaDeCupo.de_instante(usuario_id, ahora)
        try:
            self._importaciones.crear_con_cupo(usuario_id, importacion, ventana.dia, self._limite)
        except CupoAgotado:
            raise CupoAgotado(ventana.segundos_hasta_el_cambio(ahora)) from None
        url = self._almacen.url_de_subida(usuario_id, id_, TAMANO_MAXIMO_BYTES, ahora)
        return importacion, url
