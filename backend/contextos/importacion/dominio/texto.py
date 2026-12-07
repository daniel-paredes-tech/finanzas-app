"""Normalizar textos para compararlos: sin mayúsculas, sin tildes y con los espacios colapsados.

"  Educación " y "EDUCACION" son lo mismo para una cabecera o un nombre de categoría.
"""

import unicodedata


def clave(texto: str) -> str:
    sin_tildes = "".join(
        c for c in unicodedata.normalize("NFKD", texto) if not unicodedata.combining(c)
    )
    return " ".join(sin_tildes.casefold().split())
