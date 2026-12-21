"""Caso de uso: empezar a preparar el archivo con todos los datos de una persona (plan 3.1).

La exportación y su cupo diario (D6) se crean juntos: un id repetido no gasta cupo, y sin cupo
no se crea. El día del cupo es el UTC, como el del ADR 0019. Del INSERT de `EXPORT#` sale
`ExportacionSolicitada` (outbox) y cada contexto escribe su parte.
"""

from __future__ import annotations

from compartido.cupo import VentanaDeCupo
from contextos.portabilidad.aplicacion.reloj import Reloj
from contextos.portabilidad.aplicacion.repositorio_exportaciones import RepositorioDeExportaciones
from contextos.portabilidad.dominio.errores import CupoAgotado
from contextos.portabilidad.dominio.exportacion import Exportacion

LIMITE_DIARIO = 3


class PedirExportacion:
    def __init__(
        self,
        exportaciones: RepositorioDeExportaciones,
        reloj: Reloj,
        limite_diario: int = LIMITE_DIARIO,
    ) -> None:
        self._exportaciones = exportaciones
        self._reloj = reloj
        self._limite = limite_diario

    def ejecutar(self, usuario_id: str, id_: str) -> Exportacion:
        ahora = self._reloj()
        exportacion = Exportacion.nueva(id_, ahora)
        ventana = VentanaDeCupo.de_instante(usuario_id, ahora)
        try:
            self._exportaciones.crear_con_cupo(usuario_id, exportacion, ventana.dia, self._limite)
        except CupoAgotado:
            raise CupoAgotado(ventana.segundos_hasta_el_cambio(ahora)) from None
        return exportacion
