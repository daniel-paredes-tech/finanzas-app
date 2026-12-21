"""Caso de uso: escribir la parte de plantillas de una exportación (mejora 05, ADR 0036).

Formato portable (`PartePlantillas` de `contratos/portabilidad/archivo.v1.json`): sin `usos`
(se recalculan en la otra instalación, ADR 0018), `version` ni fechas técnicas. La parte se
escribe siempre, también vacía: la montadora espera las cuatro.
"""

from __future__ import annotations

from typing import Any

from compartido import partes_portables
from contextos.plantillas.aplicacion.almacen_de_partes import AlmacenDePartes
from contextos.plantillas.aplicacion.listar_plantillas import TOPE_DE_LECTURA
from contextos.plantillas.aplicacion.repositorio import RepositorioDePlantillas
from contextos.plantillas.dominio.plantilla import Plantilla

CONTEXTO = "plantillas"


class ExportarPlantillas:
    def __init__(self, repositorio: RepositorioDePlantillas, almacen: AlmacenDePartes) -> None:
        self._repositorio = repositorio
        self._almacen = almacen

    def ejecutar(self, usuario_id: str, id_exportacion: str) -> None:
        plantillas = self._repositorio.listar(usuario_id, limite=TOPE_DE_LECTURA)
        contenido = partes_portables.parte(CONTEXTO, [a_portable(p) for p in plantillas])
        self._almacen.escribir_parte_exportada(usuario_id, id_exportacion, contenido)


def a_portable(plantilla: Plantilla) -> dict[str, Any]:
    datos = plantilla.datos
    portable: dict[str, Any] = {
        "id": plantilla.id,
        "nombre": datos.nombre,
        "tipo": datos.tipo.value,
        "categoria": datos.categoria.value,
        "etiquetas": list(datos.etiquetas),
        "orden": datos.orden,
    }
    if datos.importe is not None:
        portable["importeCentimos"] = datos.importe.centimos
    if datos.metodo_pago is not None:
        portable["metodoPago"] = datos.metodo_pago.value
    if datos.naturaleza_gasto is not None:
        portable["naturalezaGasto"] = datos.naturaleza_gasto.value
    return portable
