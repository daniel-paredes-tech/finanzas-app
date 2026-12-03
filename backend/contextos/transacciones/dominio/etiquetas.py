"""Normalización de etiquetas libres (`#viaje-lisboa`).

Pasos, en este orden:
1. Unicode NFC: une las tildes descompuestas ("e" + tilde combinada → "é"), que macOS puede
   enviar. Se ven igual, pero sin esto serían claves distintas.
2. Sin espacios al principio ni al final, y en minúsculas.
3. Sin la `#` inicial (una sola).
4. Los espacios interiores, como un guion.
5. Debe quedar `[a-z0-9ñáéíóúü-]{1,30}`. Si no, error: no se inventa una etiqueta.
"""

import re
import unicodedata
from collections.abc import Sequence

from contextos.transacciones.dominio.errores import ErrorDeCampo, TransaccionInvalida

MAX_ETIQUETAS = 10
_FORMATO = re.compile(r"[a-zñáéíóúü0-9-]{1,30}")
_ESPACIOS = re.compile(r"\s+")


class EtiquetaInvalida(TransaccionInvalida):
    """Una o más etiquetas no se pueden normalizar, o hay demasiadas."""


def es_etiqueta_normalizada(texto: str) -> bool:
    return _FORMATO.fullmatch(texto) is not None


def normalizar_etiqueta(texto: object, campo: str = "etiqueta") -> str:
    if not isinstance(texto, str):
        raise EtiquetaInvalida((ErrorDeCampo(campo, "Debe ser un texto."),))
    limpio = unicodedata.normalize("NFC", texto).strip().lower()
    limpio = limpio.removeprefix("#")
    limpio = _ESPACIOS.sub("-", limpio)
    if not es_etiqueta_normalizada(limpio):
        raise EtiquetaInvalida(
            (
                ErrorDeCampo(
                    campo,
                    "Usa de 1 a 30 letras, números o guiones (se admite una # al principio).",
                ),
            )
        )
    return limpio


def normalizar_etiquetas(textos: object) -> tuple[str, ...]:
    """Normaliza una lista: quita las repetidas (conservando el orden) y admite hasta 10.

    `None` es una lista vacía. Informa de todas las etiquetas inválidas a la vez.
    """
    if textos is None:
        return ()
    # Un texto suelto también es una Sequence: "viaje" serían 5 etiquetas de una letra.
    if not isinstance(textos, Sequence) or isinstance(textos, str | bytes):
        raise EtiquetaInvalida((ErrorDeCampo("etiquetas", "Debe ser una lista de textos."),))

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
    if len(normalizadas) > MAX_ETIQUETAS:
        raise EtiquetaInvalida(
            (ErrorDeCampo("etiquetas", f"Como máximo {MAX_ETIQUETAS} etiquetas."),)
        )
    return tuple(normalizadas)
