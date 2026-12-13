"""Del dominio de importacion al JSON del contrato (`UrlDeSubida`, `Importacion`)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from contextos.importacion.aplicacion.almacen_de_archivos import UrlDeSubida
from contextos.importacion.dominio.importacion import TAMANO_MAXIMO_BYTES, Importacion


def _instante(momento: datetime) -> str:
    return momento.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def url_a_json(id_importacion: str, url: UrlDeSubida) -> dict[str, Any]:
    return {
        "id": id_importacion,
        "url": url.url,
        "campos": dict(url.campos),
        "caducaEn": _instante(url.caduca_en),
        "tamanoMaximoBytes": TAMANO_MAXIMO_BYTES,
    }


def importacion_a_json(importacion: Importacion, ahora: datetime) -> dict[str, Any]:
    """La importación **visible**: si se atascó, RECHAZADA por plazo (mantenimiento 01, B2;
    la regla es del dominio)."""
    importacion = importacion.visible_en(ahora)
    informe = importacion.informe
    return {
        "id": importacion.id,
        "estado": importacion.estado.value,
        "creadaEn": _instante(importacion.creada_en),
        "filasTotales": informe.filas_totales,
        "nuevas": informe.nuevas,
        "yaImportadas": informe.ya_importadas,
        "posiblesDuplicadas": [
            {
                "fila": p.fila,
                "fecha": p.fecha.isoformat(),
                "importeCentimos": p.importe_centimos,
                "concepto": p.concepto,
                "parecidaA": p.parecida_a,
            }
            for p in informe.posibles_duplicadas
        ],
        "errores": [{"fila": e.fila, "motivo": e.motivo} for e in informe.errores],
        "motivoRechazo": informe.motivo_rechazo,
    }
