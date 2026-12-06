"""Traducción de la salida: Transaccion → JSON del contrato, y errores → `problem+json`.

No depende de Powertools: devuelve diccionarios. `api.py` los envuelve en su `Response`.
"""

from datetime import UTC, datetime
from typing import Any

from compartido.problemas import Problema, TipoDeProblema
from contextos.transacciones.dominio.errores import TransaccionInvalida
from contextos.transacciones.dominio.transaccion import Transaccion

# Nombres del dominio → nombres de la API, para los campos de los errores de validación.
_CAMPOS_API = {
    "importe_centimos": "importeCentimos",
    "metodo_pago": "metodoPago",
    "naturaleza_gasto": "naturalezaGasto",
    "creado_en": "creadoEn",
    "actualizado_en": "actualizadoEn",
    "origen_id": "origenId",
}


def transaccion_a_json(transaccion: Transaccion) -> dict[str, Any]:
    """El esquema `Transaccion` de contratos/api/openapi.yaml. Siempre todos los campos."""
    datos = transaccion.datos
    return {
        "id": transaccion.id,
        "fecha": transaccion.fecha.isoformat(),
        "tipo": datos.tipo.value,
        "importeCentimos": datos.importe.centimos,
        "categoria": datos.categoria.value,
        "metodoPago": datos.metodo_pago.value,
        "naturalezaGasto": None if datos.naturaleza_gasto is None else datos.naturaleza_gasto.value,
        "etiquetas": list(datos.etiquetas),
        "nota": datos.nota,
        "origen": transaccion.origen.value,
        "origenId": transaccion.origen_id,
        "version": transaccion.version,
        "creadoEn": _instante(transaccion.creado_en),
        "actualizadoEn": _instante(transaccion.actualizado_en),
    }


def ruta_de(fecha: str, id_: str) -> str:
    """La ruta de una transacción en la API (cabecera Location)."""
    return f"/v1/transacciones/{fecha}/{id_}"


def problema_de_validacion(error: TransaccionInvalida) -> Problema:
    errores = tuple((_campo_api(e.campo), e.mensaje) for e in error.errores)
    return Problema(TipoDeProblema.VALIDACION, errores=errores)


def _campo_api(campo: str) -> str:
    # "etiquetas[2]" no cambia; "importe_centimos" pasa a "importeCentimos".
    return _CAMPOS_API.get(campo, campo)


def _instante(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
