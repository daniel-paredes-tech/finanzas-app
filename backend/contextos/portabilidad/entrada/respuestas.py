"""Del dominio de portabilidad al JSON del contrato (`Exportacion`, `UrlDeSubidaDePortabilidad`,
`ImportacionDePortabilidad`)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any

from contextos.portabilidad.aplicacion.almacen_de_portabilidad import UrlFirmada
from contextos.portabilidad.dominio.descartes import Descartes
from contextos.portabilidad.dominio.exportacion import Exportacion
from contextos.portabilidad.dominio.importacion_completa import (
    TAMANO_MAXIMO_BYTES,
    Estado,
    ImportacionCompleta,
)
from contextos.portabilidad.dominio.partes import PARTES
from contextos.portabilidad.dominio.recuento import Recuento
from contextos.portabilidad.dominio.resultados_visibles import TransaccionesVisibles, Visible
from contextos.portabilidad.dominio.resumen import Resumen

_SIN_RESULTADOS = (Estado.ESPERANDO_ARCHIVO, Estado.VALIDANDO, Estado.BORRADOR)


def _instante(momento: datetime | None) -> str | None:
    return None if momento is None else momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _descartes(descartes: Descartes) -> dict[str, Any]:
    return {"noValidos": descartes.no_validos, "motivos": list(descartes.motivos)}


def _fecha(valor: date | None) -> str | None:
    return None if valor is None else valor.isoformat()


def _recuento(recuento: Recuento | None) -> dict[str, int] | None:
    if recuento is None:
        return None
    return {
        "transacciones": recuento.transacciones,
        "plantillas": recuento.plantillas,
        "presupuestos": recuento.presupuestos,
        "recurrentes": recuento.recurrentes,
    }


def exportacion_a_json(exportacion: Exportacion, url: UrlFirmada | None) -> dict[str, Any]:
    """La exportación ya visible (con los plazos aplicados) y, si está LISTA, su enlace."""
    return {
        "id": exportacion.id,
        "estado": exportacion.estado.value,
        "creadaEn": _instante(exportacion.creada_en),
        "listaEn": _instante(exportacion.lista_en),
        "recuento": _recuento(exportacion.recuento),
        "tamanoBytes": exportacion.tamano_bytes,
        "urlDescarga": None if url is None else url.url,
        "urlCaducaEn": None if url is None else _instante(url.caduca_en),
        "motivoFallo": exportacion.motivo_fallo,
    }


def url_a_json(id_: str, url: UrlFirmada) -> dict[str, Any]:
    return {
        "id": id_,
        "url": url.url,
        "campos": dict(url.campos or {}),
        "caducaEn": _instante(url.caduca_en),
        "tamanoMaximoBytes": TAMANO_MAXIMO_BYTES,
    }


def importacion_a_json(importacion: ImportacionCompleta, ahora: datetime) -> dict[str, Any]:
    """La importación **visible**: con los plazos aplicados (la regla es del dominio)."""
    visible = importacion.visible_en(ahora)
    return {
        "id": visible.id,
        "estado": visible.estado.value,
        "creadaEn": _instante(visible.creada_en),
        "resumen": _resumen(visible.resumen),
        "motivoRechazo": visible.motivo_rechazo if visible.estado is Estado.RECHAZADA else None,
        "confirmableHasta": (
            _instante(visible.confirmable_hasta) if visible.estado is Estado.BORRADOR else None
        ),
        "resultados": None if visible.estado in _SIN_RESULTADOS else _resultados(visible),
    }


def _resumen(resumen: Resumen | None) -> dict[str, Any] | None:
    if resumen is None:
        return None
    return {
        "formatVersion": resumen.format_version,
        "exportadoEn": _instante(resumen.exportado_en),
        "recuento": _recuento(resumen.recuento),
        "descartes": {c: _descartes(resumen.descartes_de(c)) for c in PARTES},
        "primeraFecha": _fecha(resumen.primera_fecha),
        "ultimaFecha": _fecha(resumen.ultima_fecha),
    }


def _resultados(importacion: ImportacionCompleta) -> dict[str, Any] | None:
    if importacion.confirmada_en is None:
        return None  # rechazada o caducada: nunca se confirmó
    return {c: _resultado(v) for c, v in importacion.resultados_visibles().items()}


def _resultado(resultado: Visible | None) -> dict[str, Any] | None:
    if resultado is None:
        return None
    comunes = {"noImportadas": resultado.no_importadas, "motivos": list(resultado.motivos)}
    if isinstance(resultado, TransaccionesVisibles):
        return {"pedidas": resultado.pedidas, "yaPedidas": resultado.ya_pedidas} | comunes
    return {"nuevas": resultado.nuevas, "yaExistian": resultado.ya_existian} | comunes
