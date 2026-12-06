"""Texto libre seguro de mostrar: sin caracteres que puedan falsear cómo se ve.

Pieza técnica de seguridad (revisión de la etapa 2, R8), común a la nota de una transacción y
al nombre de una plantilla. Cuánto puede medir cada texto es regla de cada dominio.
"""

import re

# Caracteres de cambio de dirección del texto (bidi): pueden falsear cómo se ve un texto en la
# web o en un CSV (p. ej. darle la vuelta a un importe).
_BIDI = "‪-‮⁦-⁩"
# De varias líneas (una nota): control salvo tabulador y saltos de línea, y bidi.
_PROHIBIDOS_MULTILINEA = re.compile(f"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f{_BIDI}]")
# De una línea (un nombre): además, ni tabuladores ni saltos de línea de ningún tipo.
_PROHIBIDOS_UNA_LINEA = re.compile(f"[\x00-\x1f\x7f\x85  {_BIDI}]")


def tiene_caracteres_prohibidos(texto: str, *, multilinea: bool) -> bool:
    patron = _PROHIBIDOS_MULTILINEA if multilinea else _PROHIBIDOS_UNA_LINEA
    return patron.search(texto) is not None
