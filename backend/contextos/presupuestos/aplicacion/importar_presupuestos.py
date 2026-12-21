"""Caso de uso: cargar la parte de presupuestos de una importación (mejora 05, plan 6 R3).

Crea los que no hay (la categoría es su identidad; gana el de la cuenta, D3), con `version` 1 y
la fecha de la importación. Por cada `ultimoMesAvisado` que no sea anterior al mes actual deja
la marca de aviso (D4): ese email ya se envió en la otra instalación y no se repite. Un mes
pasado no deja nada (nunca se avisa de un mes pasado). El resultado se escribe una vez.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from compartido import partes_portables
from compartido.hora_peninsular import fecha_peninsular
from compartido.mes import Mes, MesInvalido
from contextos.presupuestos.aplicacion.almacen_de_partes import AlmacenDePartes
from contextos.presupuestos.aplicacion.marcas_de_aviso import MarcasDeAviso
from contextos.presupuestos.aplicacion.reloj import Reloj
from contextos.presupuestos.aplicacion.repositorio import RepositorioDePresupuestos
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.errores import (
    ErrorDeCampo,
    PresupuestoInvalido,
    PresupuestoYaExiste,
)
from contextos.presupuestos.dominio.presupuesto import Presupuesto

CONTEXTO = "presupuestos"


class ImportarPresupuestos:
    def __init__(
        self,
        repositorio: RepositorioDePresupuestos,
        marcas: MarcasDeAviso,
        almacen: AlmacenDePartes,
        reloj: Reloj,
    ) -> None:
        self._repositorio = repositorio
        self._marcas = marcas
        self._almacen = almacen
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_importacion: str) -> None:
        contenido = self._almacen.leer_parte_importada(usuario_id, id_importacion)
        if contenido is None:
            sin_parte = partes_portables.sin_parte()
            self._almacen.escribir_resultado(usuario_id, id_importacion, sin_parte)
            return
        ahora = self._reloj()
        mes_actual = Mes.de_fecha(fecha_peninsular(ahora))
        resultado = partes_portables.ResultadoEnCurso()
        for elemento in partes_portables.elementos_de(contenido, CONTEXTO):
            try:
                presupuesto = _presupuesto(elemento, ahora)
            except (PresupuestoInvalido, AttributeError):
                resultado.no_importada(partes_portables.DATOS_NO_VALIDOS)
                continue
            self._marcar_aviso(usuario_id, presupuesto.categoria, elemento, mes_actual)
            if self._crear(usuario_id, presupuesto):
                resultado.nuevas += 1
            else:
                resultado.ya_existian += 1
        self._almacen.escribir_resultado(usuario_id, id_importacion, resultado.a_json())

    def _marcar_aviso(
        self, usuario_id: str, categoria: CategoriaGasto, elemento: dict[str, Any], actual: Mes
    ) -> None:
        try:
            avisado = Mes.desde_texto(elemento.get("ultimoMesAvisado"))
        except MesInvalido:
            return  # sin marca (o una que no es un mes): no hay aviso que recordar
        if avisado >= actual:
            self._marcas.marcar(usuario_id, categoria, avisado)

    def _crear(self, usuario_id: str, presupuesto: Presupuesto) -> bool:
        if self._repositorio.obtener(usuario_id, presupuesto.categoria) is not None:
            return False
        try:
            self._repositorio.crear(usuario_id, presupuesto)
        except PresupuestoYaExiste:
            return False  # otra entrega del evento lo acaba de crear
        return True


def _presupuesto(elemento: dict[str, Any], ahora: datetime) -> Presupuesto:
    categoria = CategoriaGasto.desde_texto(elemento.get("categoria"))
    if categoria is None:
        raise PresupuestoInvalido((ErrorDeCampo("categoria", "No es una categoría de gasto."),))
    # Presupuesto comprueba el límite (PresupuestoInvalido, sin el valor).
    limite: Any = elemento.get("limiteMensualCentimos")
    return Presupuesto.crear(categoria, limite, ahora)
