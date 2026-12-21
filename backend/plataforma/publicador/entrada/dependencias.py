"""Construcción del caso de uso de `finanzas-publicador-eventos`.

Es el único sitio que conoce a la vez a los contextos (sus traductores públicos) y a AWS. La
configuración llega por variables de entorno (CLAUDE.md 3.3).
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import TYPE_CHECKING

import boto3

from compartido.eventos import Traductor
from contextos.importacion.publicacion import traductor as traductor_importacion
from contextos.informes.publicacion import traductor as traductor_informes
from contextos.portabilidad.publicacion import traductor as traductor_portabilidad
from contextos.recurrentes.publicacion import traductor as traductor_recurrentes
from contextos.transacciones.publicacion import traductor as traductor_transacciones
from plataforma.publicador.aplicacion.publicar_cambios import PublicarCambios
from plataforma.publicador.infraestructura.publicador_eventbridge import PublicadorEventBridge

if TYPE_CHECKING:
    from mypy_boto3_events.client import EventBridgeClient

# El traductor de cada `tipoEntidad` que produce eventos. Al añadir uno, hay que añadir también
# su `tipoEntidad` a los criterios de filtro del mapeo de Streams (ADR 0015), o nunca llegará.
TRADUCTORES: Mapping[str, Traductor] = {
    "Transaccion": traductor_transacciones.traducir,
    "ResumenMensual": traductor_informes.traducir,
    "SolicitudTransaccion": traductor_importacion.traducir,  # ADR 0020
    "Recurrente": traductor_recurrentes.traducir,  # ADR 0023: la marca del mes
    # ADR 0036: el filtro solo deja pasar el INSERT de las dos primeras y el MODIFY a CONFIRMADA.
    "Exportacion": traductor_portabilidad.traducir,
    "ImportacionCompleta": traductor_portabilidad.traducir,
    "SolicitudTransaccionPortabilidad": traductor_portabilidad.traducir,
}


def publicar_cambios_desde_entorno() -> PublicarCambios:
    # Sin region_name: en Lambda, boto3 toma la región del entorno (AWS_REGION).
    return publicar_cambios_con_cliente(boto3.client("events"), _variable("BUS_EVENTOS"))


def publicar_cambios_con_cliente(cliente: EventBridgeClient, nombre_bus: str) -> PublicarCambios:
    return PublicarCambios(TRADUCTORES, PublicadorEventBridge(cliente, nombre_bus))


def _variable(nombre: str) -> str:
    valor = os.environ.get(nombre)
    if not valor:
        raise RuntimeError(f"Falta la variable de entorno {nombre}.")
    return valor
