"""Texto libre seguro de mostrar: sin caracteres que puedan falsear cómo se ve.

Pieza técnica de seguridad (revisión de la etapa 2, R8), común a la nota de una transacción y
al nombre de una plantilla. Cuánto puede medir cada texto es regla de cada dominio.
"""

import re

# Caracteres de cambio de dirección del texto (bidi): pueden falsear cómo se ve un texto en la
# web o en un CSV (p. ej. darle la vuelta a un importe). Escritos como escapes: los caracteres
# reales son invisibles, y en el código nadie podría revisarlos (revisión de la etapa 4, R1).
#   U+061C ALM, U+200E LRM y U+200F RLM: marcas de dirección.
#   U+202A a U+202E: incrustaciones y anulaciones (LRE, RLE, PDF, LRO, RLO).
#   U+2066 a U+2069: aislamientos (LRI, RLI, FSI, PDI).
_BIDI = "\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069"
# Los de control C1 (U+0080 a U+009F): invisibles, y U+009B (CSI) inicia secuencias de escape en
# algunos terminales (mantenimiento 01; revisión de seguridad de la etapa 8, R3).
_C1 = "\x80-\x9f"
# De varias líneas (una nota): control salvo tabulador y saltos de línea, C1 y bidi.
_PROHIBIDOS_MULTILINEA = re.compile(f"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f{_C1}{_BIDI}]")
# De una línea (un nombre): además, ni tabuladores ni saltos de línea de ningún tipo
# (U+0085 NEL, dentro de C1, y U+2028 y U+2029 separadores de línea y de párrafo), ni U+200B
# (espacio de anchura cero) ni U+FEFF: harían que dos nombres parezcan iguales sin serlo.
# U+200C y U+200D sí se admiten: los usan los emojis compuestos (revisión de la etapa 4).
_PROHIBIDOS_UNA_LINEA = re.compile(f"[\x00-\x1f\x7f{_C1}\u200b\u2028\u2029\ufeff{_BIDI}]")


def tiene_caracteres_prohibidos(texto: str, *, multilinea: bool) -> bool:
    patron = _PROHIBIDOS_MULTILINEA if multilinea else _PROHIBIDOS_UNA_LINEA
    return patron.search(texto) is not None
