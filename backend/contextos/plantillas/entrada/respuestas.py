"""Traducción de la salida: Plantilla → JSON del contrato, y errores → `problem+json`.

No depende de Powertools: devuelve diccionarios. `api.py` los envuelve en su `Response`.
"""

from datetime import UTC, datetime
from typing import Any

from compartido.problemas import Problema, TipoDeProblema
from contextos.plantillas.dominio.errores import PlantillaInvalida
from contextos.plantillas.dominio.plantilla import Plantilla

# Nombres del dominio → nombres de la API, para los campos de los errores de validación.
_CAMPOS_API = {
    "importe_centimos": "importeCentimos",
    "metodo_pago": "metodoPago",
    "naturaleza_gasto": "naturalezaGasto",
    "creado_en": "creadoEn",
    "actualizado_en": "actualizadoEn",
}


def plantilla_a_json(plantilla: Plantilla) -> dict[str, Any]:
    """El esquema `Plantilla` de contratos/api/openapi.yaml. Siempre todos los campos."""
    datos = plantilla.datos
    return {
        "id": plantilla.id,
        "nombre": datos.nombre,
        "tipo": datos.tipo.value,
        "importeCentimos": None if datos.importe is None else datos.importe.centimos,
        "categoria": datos.categoria.value,
        "metodoPago": None if datos.metodo_pago is None else datos.metodo_pago.value,
        "naturalezaGasto": None if datos.naturaleza_gasto is None else datos.naturaleza_gasto.value,
        "etiquetas": list(datos.etiquetas),
        "orden": datos.orden,
        "version": plantilla.version,
        "creadoEn": _instante(plantilla.creado_en),
        "actualizadoEn": _instante(plantilla.actualizado_en),
    }


def ruta_de(id_: str) -> str:
    """La ruta de una plantilla en la API (cabecera Location)."""
    return f"/v1/plantillas/{id_}"


def problema_de_validacion(error: PlantillaInvalida) -> Problema:
    errores = tuple((_CAMPOS_API.get(e.campo, e.campo), e.mensaje) for e in error.errores)
    return Problema(TipoDeProblema.VALIDACION, errores=errores)


def _instante(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
