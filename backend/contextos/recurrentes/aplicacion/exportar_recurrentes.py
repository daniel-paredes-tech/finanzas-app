"""Caso de uso: escribir la parte de recurrentes de una exportación (mejora 05, plan 6 R5).

Formato portable (`ParteRecurrentes`): sin `version` ni fechas técnicas, con
`ultimoMesGenerado` y `fechaGenerada` juntos (o ninguno), para que la otra instalación no vuelva
a generar un mes ya generado. La parte se escribe siempre, también vacía.
"""

from __future__ import annotations

from typing import Any

from compartido import partes_portables
from contextos.recurrentes.aplicacion.almacen_de_partes import AlmacenDePartes
from contextos.recurrentes.aplicacion.listar_recurrentes import TOPE_DE_LECTURA
from contextos.recurrentes.aplicacion.repositorio import RepositorioDeRecurrentes
from contextos.recurrentes.dominio.recurrente import Recurrente

CONTEXTO = "recurrentes"


class ExportarRecurrentes:
    def __init__(self, repositorio: RepositorioDeRecurrentes, almacen: AlmacenDePartes) -> None:
        self._repositorio = repositorio
        self._almacen = almacen

    def ejecutar(self, usuario_id: str, id_exportacion: str) -> None:
        recurrentes = self._repositorio.listar(usuario_id, limite=TOPE_DE_LECTURA)
        contenido = partes_portables.parte(CONTEXTO, [a_portable(r) for r in recurrentes])
        self._almacen.escribir_parte_exportada(usuario_id, id_exportacion, contenido)


def a_portable(recurrente: Recurrente) -> dict[str, Any]:
    datos = recurrente.datos
    portable: dict[str, Any] = {
        "id": recurrente.id,
        "nombre": datos.nombre,
        "tipo": datos.tipo.value,
        "importeCentimos": datos.importe_centimos,
        "moneda": "EUR",
        "categoria": datos.categoria.value,
        "metodoPago": datos.metodo_pago.value,
        "diaDelMes": datos.dia_del_mes,
        "activo": datos.activo,
        "etiquetas": list(datos.etiquetas),
    }
    if datos.naturaleza_gasto is not None:
        portable["naturalezaGasto"] = datos.naturaleza_gasto.value
    if recurrente.ultimo_mes_generado is not None and recurrente.ultima_fecha_generada is not None:
        portable["ultimoMesGenerado"] = str(recurrente.ultimo_mes_generado)
        portable["fechaGenerada"] = recurrente.ultima_fecha_generada.isoformat()
    return portable
