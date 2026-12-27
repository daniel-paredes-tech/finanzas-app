"""Lectura de la petición HTTP en el borde, común a todas las APIs (CLAUDE.md, sección 4).

Solo piezas técnicas: cabeceras, `Idempotency-Key`, `If-Match`, cuerpo JSON y campos que
faltan o sobran. Lo que es de cada contexto (qué campos tiene su cuerpo, sus parámetros de
ruta) vive en su `entrada/peticion.py`. Las **reglas** son del dominio.

No depende de Powertools: recibe textos y diccionarios, así se prueba sin eventos de Lambda.
"""

import json
from collections.abc import Mapping
from typing import Any

from compartido.etag import IfMatchInvalido, version_de_if_match
from compartido.ids import es_uuid_v4

# Un recurso válido ocupa como mucho unos 2 KB (una nota de 500 caracteres con tildes y 10
# etiquetas). 16 KB deja margen y evita procesar cuerpos de hasta 6 MB (seguridad, R3).
MAX_BYTES_CUERPO = 16 * 1024
# Las respuestas de error no crecen con la petición: como mucho 20 errores, y los nombres de
# campo que manda el cliente, recortados.
MAX_ERRORES = 20
MAX_LONGITUD_CAMPO = 64


class PeticionInvalida(Exception):
    """La forma de la petición no es válida (400). Lleva (campo, mensaje) por cada fallo."""

    def __init__(self, *errores: tuple[str, str]) -> None:
        self.errores = errores
        super().__init__("; ".join(campo for campo, _ in errores))


def cabeceras_en_minusculas(cabeceras: Mapping[str, str] | None) -> dict[str, str]:
    """HTTP API ya entrega los nombres en minúsculas; esto lo garantiza en cualquier caso."""
    return {nombre.lower(): valor for nombre, valor in (cabeceras or {}).items()}


def clave_de_idempotencia(cabeceras: Mapping[str, str]) -> str:
    valor = cabeceras.get("idempotency-key")
    if valor is None or not es_uuid_v4(valor):
        raise PeticionInvalida(("Idempotency-Key", "Es obligatoria y debe ser un UUID v4."))
    return valor


def version_esperada(cabeceras: Mapping[str, str]) -> int:
    """La versión del If-Match. Sin la cabecera, FaltaIfMatch (428) se propaga tal cual."""
    try:
        return version_de_if_match(cabeceras.get("if-match"))
    except IfMatchInvalido as error:
        raise PeticionInvalida(("If-Match", str(error))) from error


def cuerpo_json(texto: str | None) -> dict[str, Any]:
    if texto is not None and len(texto.encode("utf-8")) > MAX_BYTES_CUERPO:
        raise PeticionInvalida(("cuerpo", f"Como máximo {MAX_BYTES_CUERPO // 1024} KB."))
    try:
        cuerpo = json.loads(texto) if texto else None
    # JSONDecodeError, un número de miles de cifras o un JSON con miles de niveles
    except (ValueError, RecursionError):
        cuerpo = None
    if not isinstance(cuerpo, dict):
        raise PeticionInvalida(("cuerpo", "Debe ser un objeto JSON."))
    return cuerpo


def comprobar_campos(
    cuerpo: Mapping[str, Any], obligatorios: frozenset[str], opcionales: frozenset[str]
) -> None:
    """Que no falte ningún obligatorio ni sobre ninguno desconocido (additionalProperties)."""
    admitidos = obligatorios | opcionales
    errores = [(campo, "Es obligatorio.") for campo in sorted(obligatorios - cuerpo.keys())]
    errores += [(recortar(campo), "No se admite.") for campo in sorted(cuerpo.keys() - admitidos)]
    if errores:
        raise PeticionInvalida(*errores[:MAX_ERRORES])


def recortar(campo: str) -> str:
    """El nombre de un campo que manda el cliente, recortado para no reflejarlo entero."""
    if len(campo) <= MAX_LONGITUD_CAMPO:
        return campo
    return campo[: MAX_LONGITUD_CAMPO - 1] + "…"
