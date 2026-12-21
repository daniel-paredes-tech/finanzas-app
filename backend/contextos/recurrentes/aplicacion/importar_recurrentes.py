"""Caso de uso: cargar la parte de recurrentes de una importación (mejora 05, plan 6 R5).

Cada recurrente se crea con su mismo id, `version` 1, la fecha de la importación y **su marca
de generación** (`ultimo_mes_generado` y `ultima_fecha_generada`): así el ejecutor no repite un
mes ya generado en la otra instalación. El INSERT no pide nada (solo un MODIFY de la marca, ADR
0023). Gana lo que ya hay en la cuenta (D3); lo que el dominio no acepta y lo que pasa del límite
de 30 no se importa. El resultado se escribe una vez.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, cast

from compartido import partes_portables
from compartido.mes import Mes
from contextos.recurrentes.aplicacion.almacen_de_partes import AlmacenDePartes
from contextos.recurrentes.aplicacion.reloj import Reloj
from contextos.recurrentes.aplicacion.repositorio import RepositorioDeRecurrentes
from contextos.recurrentes.dominio.datos_recurrente import DatosRecurrente
from contextos.recurrentes.dominio.errores import RecurrenteYaExiste
from contextos.recurrentes.dominio.recurrente import MAX_RECURRENTES_POR_USUARIO, Recurrente

CONTEXTO = "recurrentes"


class ImportarRecurrentes:
    def __init__(
        self, repositorio: RepositorioDeRecurrentes, almacen: AlmacenDePartes, reloj: Reloj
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
        cuantos = len(self._repositorio.listar(usuario_id, limite=MAX_RECURRENTES_POR_USUARIO))
        for elemento in partes_portables.elementos_de(contenido, CONTEXTO):
            try:
                recurrente = _recurrente(elemento, ahora)
            except (ValueError, TypeError, AttributeError):
                resultado.no_importada(partes_portables.DATOS_NO_VALIDOS)
                continue
            if self._repositorio.obtener(usuario_id, recurrente.id) is not None:
                resultado.ya_existian += 1
            elif cuantos >= MAX_RECURRENTES_POR_USUARIO:
                resultado.no_importada(partes_portables.LIMITE_ALCANZADO)
            elif self._crear(usuario_id, recurrente):
                resultado.nuevas += 1
                cuantos += 1
            else:
                resultado.ya_existian += 1
        self._almacen.escribir_resultado(usuario_id, id_importacion, resultado.a_json())

    def _crear(self, usuario_id: str, recurrente: Recurrente) -> bool:
        try:
            self._repositorio.crear(usuario_id, recurrente)
        except RecurrenteYaExiste:
            return False  # otra entrega del evento lo acaba de crear
        return True


def _recurrente(elemento: dict[str, Any], ahora: datetime) -> Recurrente:
    """Lanza `ValueError` (también `RecurrenteInvalido` y `MesInvalido`) si no es válido."""
    datos = DatosRecurrente.desde_valores(
        nombre=elemento.get("nombre"),
        tipo=elemento.get("tipo"),
        importe_centimos=elemento.get("importeCentimos"),
        categoria=elemento.get("categoria"),
        metodo_pago=elemento.get("metodoPago"),
        naturaleza_gasto=elemento.get("naturalezaGasto"),
        dia_del_mes=elemento.get("diaDelMes"),
        activo=elemento.get("activo"),
        etiquetas=elemento.get("etiquetas"),
    )
    mes = elemento.get("ultimoMesGenerado")
    fecha = elemento.get("fechaGenerada")
    return Recurrente(
        # Sin str(): el dominio rechaza un id que no sea texto (str(None) daría "None").
        id=cast(str, elemento.get("id")),
        datos=datos,
        ultimo_mes_generado=None if mes is None else Mes.desde_texto(mes),
        ultima_fecha_generada=None if fecha is None else date.fromisoformat(str(fecha)),
        version=1,
        creado_en=ahora,
        actualizado_en=ahora,
    )
