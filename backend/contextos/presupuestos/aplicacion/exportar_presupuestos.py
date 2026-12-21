"""Caso de uso: escribir la parte de presupuestos de una exportación (mejora 05, plan 6 R3).

Cada presupuesto lleva su categoría y su límite y, si ya se avisó a la persona en el mes actual
(o después), `ultimoMesAvisado`: al importarlo, la otra instalación deja la marca y no repite el
email. La parte se escribe siempre, también vacía.
"""

from __future__ import annotations

from typing import Any

from compartido import partes_portables
from compartido.hora_peninsular import fecha_peninsular
from compartido.mes import Mes
from contextos.presupuestos.aplicacion.almacen_de_partes import AlmacenDePartes
from contextos.presupuestos.aplicacion.marcas_de_aviso import MarcasDeAvisoConsultables
from contextos.presupuestos.aplicacion.reloj import Reloj
from contextos.presupuestos.aplicacion.repositorio import RepositorioDePresupuestos

CONTEXTO = "presupuestos"


class ExportarPresupuestos:
    def __init__(
        self,
        repositorio: RepositorioDePresupuestos,
        marcas: MarcasDeAvisoConsultables,
        almacen: AlmacenDePartes,
        reloj: Reloj,
    ) -> None:
        self._repositorio = repositorio
        self._marcas = marcas
        self._almacen = almacen
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_exportacion: str) -> None:
        mes_actual = Mes.de_fecha(fecha_peninsular(self._reloj()))
        portables: list[dict[str, Any]] = []
        for presupuesto in self._repositorio.listar(usuario_id):
            portable: dict[str, Any] = {
                "categoria": presupuesto.categoria.value,
                "limiteMensualCentimos": presupuesto.limite_centimos,
            }
            avisado = self._marcas.ultimo_aviso_desde(usuario_id, presupuesto.categoria, mes_actual)
            if avisado is not None:
                portable["ultimoMesAvisado"] = str(avisado)
            portables.append(portable)
        contenido = partes_portables.parte(CONTEXTO, portables)
        self._almacen.escribir_parte_exportada(usuario_id, id_exportacion, contenido)
