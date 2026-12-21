"""Caso de uso: cargar la parte de plantillas de una importación (mejora 05, ADR 0036).

Cada plantilla se crea con su mismo id (así el contador de usos las cuenta solo, ADR 0018),
`version` 1 y la fecha de la importación. Gana lo que ya hay en la cuenta (D3): una con ese id
no se toca. Lo que el dominio no acepta y lo que pasa del límite de 30 no se importa. El
resultado (solo recuentos y códigos) se escribe una vez: repetirlo no cambia nada.
"""

from __future__ import annotations

from typing import Any

from compartido import partes_portables
from contextos.plantillas.aplicacion.almacen_de_partes import AlmacenDePartes
from contextos.plantillas.aplicacion.reloj import Reloj
from contextos.plantillas.aplicacion.repositorio import RepositorioDePlantillas
from contextos.plantillas.dominio.datos_plantilla import DatosPlantilla
from contextos.plantillas.dominio.errores import PlantillaInvalida, PlantillaYaExiste
from contextos.plantillas.dominio.plantilla import MAX_PLANTILLAS_POR_USUARIO, Plantilla

CONTEXTO = "plantillas"


class ImportarPlantillas:
    def __init__(
        self, repositorio: RepositorioDePlantillas, almacen: AlmacenDePartes, reloj: Reloj
    ) -> None:
        self._repositorio = repositorio
        self._almacen = almacen
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_importacion: str) -> None:
        contenido = self._almacen.leer_parte_importada(usuario_id, id_importacion)
        if contenido is None:
            sin_parte = partes_portables.sin_parte()
            self._almacen.escribir_resultado(usuario_id, id_importacion, sin_parte)
            return
        ahora = self._reloj()
        resultado = partes_portables.ResultadoEnCurso()
        cuantas = len(self._repositorio.listar(usuario_id, limite=MAX_PLANTILLAS_POR_USUARIO))
        for elemento in partes_portables.elementos_de(contenido, CONTEXTO):
            try:
                plantilla = Plantilla.crear(elemento.get("id"), _datos(elemento), ahora)
            except (PlantillaInvalida, AttributeError):
                resultado.no_importada(partes_portables.DATOS_NO_VALIDOS)
                continue
            if self._repositorio.obtener(usuario_id, plantilla.id) is not None:
                resultado.ya_existian += 1
            elif cuantas >= MAX_PLANTILLAS_POR_USUARIO:
                resultado.no_importada(partes_portables.LIMITE_ALCANZADO)
            elif self._crear(usuario_id, plantilla):
                resultado.nuevas += 1
                cuantas += 1
            else:
                resultado.ya_existian += 1
        self._almacen.escribir_resultado(usuario_id, id_importacion, resultado.a_json())

    def _crear(self, usuario_id: str, plantilla: Plantilla) -> bool:
        try:
            self._repositorio.crear(usuario_id, plantilla)
        except PlantillaYaExiste:
            return False  # otra entrega del evento la acaba de crear
        return True


def _datos(elemento: dict[str, Any]) -> DatosPlantilla:
    return DatosPlantilla.desde_valores(
        nombre=elemento.get("nombre"),
        tipo=elemento.get("tipo"),
        importe_centimos=elemento.get("importeCentimos"),
        categoria=elemento.get("categoria"),
        metodo_pago=elemento.get("metodoPago"),
        naturaleza_gasto=elemento.get("naturalezaGasto"),
        etiquetas=elemento.get("etiquetas"),
        orden=elemento.get("orden"),
    )
