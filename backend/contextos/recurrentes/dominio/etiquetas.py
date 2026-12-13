"""Normalización de etiquetas libres (`#viaje-lisboa`).

Copia a propósito de la de transacciones (ADR 0012 y 0023): un recurrente guarda las etiquetas
que llevará cada transacción que genere, así que deben normalizarse igual. Un test de contrato
pasa la misma batería de entradas por las tres copias y exige el mismo resultado.

Pasos, en este orden:
1. Como mucho 40 caracteres de entrada: un texto enorme ni se intenta normalizar.
2. Unicode NFC: une las tildes descompuestas ("e" + tilde combinada → "é"), que macOS puede
   enviar. Se ven igual, pero sin esto serían claves distintas.
3. Sin espacios al principio ni al final, y en minúsculas.
4. Sin la `#` inicial (una sola), y otra vez sin espacios a los lados: "# viaje" es "viaje".
5. Los espacios interiores, como un guion.
6. Debe quedar de 1 a 30 caracteres `[a-z0-9ñáéíóúü-]`, empezando y terminando por letra o
   número ("-", "viaje-" no valen). Si no, error: no se inventa una etiqueta.

Una lista admite como mucho 10 etiquetas, contadas en la entrada (antes de quitar las
repetidas): así nunca se recorre una lista enorme ni se devuelven miles de errores.
"""

import re
import unicodedata
from collections.abc import Sequence

from contextos.recurrentes.dominio.errores import ErrorDeCampo, RecurrenteInvalido

MAX_ETIQUETAS = 10
MAX_LONGITUD_ENTRADA = 40
_ALFANUMERICO = "a-zñáéíóúü0-9"
_FORMATO = re.compile(rf"[{_ALFANUMERICO}](?:[{_ALFANUMERICO}-]{{0,28}}[{_ALFANUMERICO}])?")
_ESPACIOS = re.compile(r"\s+")


class EtiquetaInvalida(RecurrenteInvalido):
    """Una o más etiquetas no se pueden normalizar, o hay demasiadas."""


def es_etiqueta_normalizada(texto: str) -> bool:
    return _FORMATO.fullmatch(texto) is not None


def normalizar_etiqueta(texto: object, campo: str = "etiqueta") -> str:
    if not isinstance(texto, str):
        raise EtiquetaInvalida((ErrorDeCampo(campo, "Debe ser un texto."),))
    if len(texto) <= MAX_LONGITUD_ENTRADA:
        limpio = unicodedata.normalize("NFC", texto).strip().lower()
        limpio = limpio.removeprefix("#").strip()
        limpio = _ESPACIOS.sub("-", limpio)
        if es_etiqueta_normalizada(limpio):
            return limpio
    raise EtiquetaInvalida(
        (
            ErrorDeCampo(
                campo,
                "Usa de 1 a 30 letras, números o guiones, empezando y terminando por letra "
                "o número (se admite una # al principio).",
            ),
        )
    )


def normalizar_etiquetas(textos: object) -> tuple[str, ...]:
    """Normaliza una lista de hasta 10 y quita las repetidas, conservando el orden.

    `None` es una lista vacía. Informa de todas las etiquetas inválidas a la vez.
    """
    if textos is None:
        return ()
    # Un texto suelto también es una Sequence: "viaje" serían 5 etiquetas de una letra.
    if not isinstance(textos, Sequence) or isinstance(textos, str | bytes):
        raise EtiquetaInvalida((ErrorDeCampo("etiquetas", "Debe ser una lista de textos."),))
    # Antes de recorrerla (seguridad, R3): ni se normaliza una lista enorme.
    if len(textos) > MAX_ETIQUETAS:
        raise EtiquetaInvalida(
            (ErrorDeCampo("etiquetas", f"Como máximo {MAX_ETIQUETAS} etiquetas."),)
        )

    normalizadas: list[str] = []
    errores: list[ErrorDeCampo] = []
    for posicion, texto in enumerate(textos):
        try:
            etiqueta = normalizar_etiqueta(texto, f"etiquetas[{posicion}]")
        except EtiquetaInvalida as error:
            errores.extend(error.errores)
            continue
        if etiqueta not in normalizadas:
            normalizadas.append(etiqueta)

    if errores:
        raise EtiquetaInvalida(tuple(errores))
    return tuple(normalizadas)
