"""Traducción de la salida: Recurrente → JSON del contrato, y errores → `problem+json`."""

from datetime import UTC, datetime
from typing import Any

from compartido.problemas import Problema, TipoDeProblema
from contextos.recurrentes.dominio.errores import RecurrenteInvalido
from contextos.recurrentes.dominio.recurrente import Recurrente

# Nombres del dominio → nombres de la API, para los campos de los errores de validación.
_CAMPOS_API = {
    "importe_centimos": "importeCentimos",
    "metodo_pago": "metodoPago",
    "naturaleza_gasto": "naturalezaGasto",
    "dia_del_mes": "diaDelMes",
}


def recurrente_a_json(recurrente: Recurrente) -> dict[str, Any]:
    """El esquema `Recurrente` de contratos/api/openapi.yaml. Siempre todos los campos."""
    datos = recurrente.datos
    return {
        "id": recurrente.id,
        "nombre": datos.nombre,
        "tipo": datos.tipo.value,
        "importeCentimos": datos.importe_centimos,
        "categoria": datos.categoria.value,
        "metodoPago": datos.metodo_pago.value,
        "naturalezaGasto": None if datos.naturaleza_gasto is None else datos.naturaleza_gasto.value,
        "diaDelMes": datos.dia_del_mes,
        "activo": datos.activo,
        "etiquetas": list(datos.etiquetas),
        "ultimoMesGenerado": (
            None if recurrente.ultimo_mes_generado is None else str(recurrente.ultimo_mes_generado)
        ),
        "version": recurrente.version,
        "creadoEn": _instante(recurrente.creado_en),
        "actualizadoEn": _instante(recurrente.actualizado_en),
    }


def ruta_de(id_: str) -> str:
    """La ruta de un recurrente en la API (cabecera Location)."""
    return f"/v1/recurrentes/{id_}"


def problema_de_validacion(error: RecurrenteInvalido) -> Problema:
    errores = tuple((_CAMPOS_API.get(e.campo, e.campo), e.mensaje) for e in error.errores)
    return Problema(TipoDeProblema.VALIDACION, errores=errores)


def _instante(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
