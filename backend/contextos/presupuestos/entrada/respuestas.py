"""Traducción de la salida: Presupuesto → JSON del contrato, y errores → `problem+json`."""

from datetime import UTC, datetime
from typing import Any

from compartido.problemas import Problema, TipoDeProblema
from contextos.presupuestos.dominio.errores import PresupuestoInvalido
from contextos.presupuestos.dominio.presupuesto import Presupuesto

# Nombres del dominio → nombres de la API, para los errores de validación.
_CAMPOS_API = {"limite_centimos": "limiteMensualCentimos"}


def presupuesto_a_json(presupuesto: Presupuesto) -> dict[str, Any]:
    """El esquema `Presupuesto` de contratos/api/openapi.yaml."""
    return {
        "categoria": presupuesto.categoria.value,
        "limiteMensualCentimos": presupuesto.limite_centimos,
        "version": presupuesto.version,
        "creadoEn": _instante(presupuesto.creado_en),
        "actualizadoEn": _instante(presupuesto.actualizado_en),
    }


def ruta_de(presupuesto: Presupuesto) -> str:
    """La ruta del presupuesto en la API (cabecera Location)."""
    return f"/v1/presupuestos/{presupuesto.categoria.value}"


def problema_de_validacion(error: PresupuestoInvalido) -> Problema:
    errores = tuple((_CAMPOS_API.get(e.campo, e.campo), e.mensaje) for e in error.errores)
    return Problema(TipoDeProblema.VALIDACION, errores=errores)


def _instante(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
