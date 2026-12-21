"""Caso de uso: pedir las transacciones de una importación confirmada (plan 3.2; ADR 0036).

Por cada transacción de la parte `transacciones.import.json`, una solicitud `PORTSOLTX#` (el
outbox: de su INSERT sale `TransaccionSolicitada`), a 10 por segundo para no pasar de los techos
de escritura de la tabla. Ya pedida en otra importación: `ya_pedidas`; ya pedida por esta misma
(un reintento tras un fallo a medias): cuenta como pedida. El resultado se guarda una sola vez
(el primero gana), así que el evento puede llegar dos veces.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any

from contextos.portabilidad.aplicacion.almacen_de_portabilidad import AlmacenDePortabilidad
from contextos.portabilidad.aplicacion.reloj import Reloj
from contextos.portabilidad.aplicacion.repositorio_importaciones import RepositorioDeImportaciones
from contextos.portabilidad.aplicacion.repositorio_solicitudes import (
    RepositorioDeSolicitudes,
    ResultadoDeRegistro,
)
from contextos.portabilidad.dominio.resultados import ResultadoDeTransacciones

CONTEXTO = "transacciones"
PAUSA_ENTRE_SOLICITUDES = 0.1  # segundos: como mucho 10 escrituras por segundo


class ParteDeTransaccionesNoEncontrada(Exception):
    """La parte ya no está en el bucket (no debería: se confirma antes de 12 h)."""


class PedirTransaccionesImportadas:
    def __init__(
        self,
        importaciones: RepositorioDeImportaciones,
        solicitudes: RepositorioDeSolicitudes,
        almacen: AlmacenDePortabilidad,
        reloj: Reloj,
        pausa: Callable[[float], None],
    ) -> None:
        self._importaciones = importaciones
        self._solicitudes = solicitudes
        self._almacen = almacen
        self._reloj = reloj
        self._pausa = pausa

    def ejecutar(self, usuario_id: str, id_: str) -> ResultadoDeTransacciones:
        importacion = self._importaciones.obtener(usuario_id, id_)
        anterior = None if importacion is None else importacion.resultados.get(CONTEXTO)
        if isinstance(anterior, ResultadoDeTransacciones):
            return anterior  # el evento repetido de una importación ya pedida entera
        pedidas = ya_pedidas = 0
        for posicion, solicitud in enumerate(self._transacciones(usuario_id, id_)):
            if posicion > 0:
                self._pausa(PAUSA_ENTRE_SOLICITUDES)
            registro = self._solicitudes.registrar(usuario_id, solicitud, id_, self._reloj())
            if registro is ResultadoDeRegistro.YA_PEDIDA_ANTES:
                ya_pedidas += 1
            else:
                pedidas += 1
        resultado = ResultadoDeTransacciones(pedidas=pedidas, ya_pedidas=ya_pedidas)
        self._importaciones.guardar_resultado(usuario_id, id_, CONTEXTO, resultado)
        return resultado

    def _transacciones(self, usuario_id: str, id_: str) -> list[dict[str, Any]]:
        contenido = self._almacen.leer_parte_importada(usuario_id, id_, CONTEXTO)
        if contenido is None:
            raise ParteDeTransaccionesNoEncontrada()
        parte = json.loads(contenido)
        transacciones: list[dict[str, Any]] = parte[CONTEXTO]
        return transacciones
