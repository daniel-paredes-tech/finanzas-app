"""Caso de uso: crear la transacción que pide otro contexto con `TransaccionSolicitada`
(ADR 0005 y 0020). Lo usa la Lambda `finanzas-solicitudes-transacciones`.

- Solo para los orígenes que inicia el sistema (`IMPORTACION`, `RECURRENTE`) y con un ID
  determinista: sin él, la marca de borrado no serviría.
- Naturalmente idempotente: una solicitud repetida da `YA_EXISTIA` y no toca nada.
- Lo que la persona borró a propósito da `BORRADA_A_PROPOSITO` y no se recrea.
"""

from __future__ import annotations

from contextos.transacciones.aplicacion.reloj import Reloj
from contextos.transacciones.aplicacion.repositorio import (
    RepositorioDeTransacciones,
    ResultadoDeSolicitud,
)
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.id_determinista import es_id_determinista
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.transaccion import Transaccion

ORIGENES_SOLICITABLES = frozenset({Origen.IMPORTACION, Origen.RECURRENTE})


class OrigenNoSolicitable(ValueError):
    """La solicitud no viene de un origen del sistema o su ID no es determinista."""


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
        origen_id: str,
    ) -> ResultadoDeSolicitud:
        if origen not in ORIGENES_SOLICITABLES:
            raise OrigenNoSolicitable("Ese origen no se puede pedir por evento.")
        if not es_id_determinista(id_):
            raise OrigenNoSolicitable("Una transacción pedida necesita un ID determinista.")
        transaccion = Transaccion.registrar(id_, datos, self._reloj(), origen, origen_id)
        return self._repositorio.crear_solicitada(usuario_id, transaccion)
