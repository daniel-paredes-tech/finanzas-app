"""Caso de uso: crear la transacción que pide otro contexto con `TransaccionSolicitada`
(ADR 0005 y 0020). Lo usa la Lambda `finanzas-solicitudes-transacciones`.

- Solo para los orígenes que inicia el sistema (`IMPORTACION`, `RECURRENTE`) y con el ID
  determinista de **ese** origen (`IMP-` o `REC-`): es el que se puede volver a pedir.
- Portabilidad (ADR 0036, enmienda del ADR 0005) pide cualquier origen, con el id y el
  `origenId` originales y la regla de id de **su** origen (`MANUAL` sin `origenId`).
- Naturalmente idempotente: una solicitud repetida da `YA_PEDIDA` y no toca nada, aunque la
  persona haya movido de fecha o borrado la transacción (la guarda `TXID#`, también en las
  manuales que pide portabilidad).
"""

from __future__ import annotations

from contextos.transacciones.aplicacion.reloj import Reloj
from contextos.transacciones.aplicacion.repositorio import (
    RepositorioDeTransacciones,
    ResultadoDeSolicitud,
)
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.id_determinista import id_cuadra_con_origen
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion

ORIGENES_SOLICITABLES = frozenset({Origen.IMPORTACION, Origen.RECURRENTE})


class OrigenNoSolicitable(ValueError):
    """La solicitud no viene de un origen del sistema o su ID no es el de ese origen."""


class CrearTransaccionSolicitada:
    def __init__(self, repositorio: RepositorioDeTransacciones, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(
        self,
        usuario_id: str,
        id_: str,
        datos: DatosTransaccion,
        origen: Origen,
        origen_id: str | None,
        desde_portabilidad: bool = False,
    ) -> ResultadoDeSolicitud:
        if not desde_portabilidad and origen not in ORIGENES_SOLICITABLES:
            raise OrigenNoSolicitable("Ese origen no se puede pedir por evento.")
        if not id_cuadra_con_origen(id_, origen):
            raise OrigenNoSolicitable("Una transacción pedida necesita el ID de su origen.")
        transaccion = Transaccion.registrar(id_, datos, self._reloj(), origen, origen_id)
        return self._repositorio.crear_solicitada(usuario_id, transaccion)
