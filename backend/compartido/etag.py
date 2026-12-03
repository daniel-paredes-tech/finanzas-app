"""ETag e If-Match para el bloqueo optimista en la API (CLAUDE.md 3.4, ADR 0009).

El ETag es la `version` del ítem entre comillas (`"3"`): un ETag fuerte. En If-Match solo se
admite exactamente ese formato. `*` ("cualquier versión") se saltaría el bloqueo, un ETag
débil (`W/"3"`) no vale para If-Match (exige comparación fuerte) y una lista no tiene
sentido para un solo recurso.
"""

import re

# Hasta 10 cifras: de sobra para contar ediciones, y evita convertir textos enormes.
_IF_MATCH = re.compile(r'"([1-9][0-9]{0,9})"')


class FaltaIfMatch(Exception):
    """No hay cabecera If-Match: 428 Precondition Required."""


class IfMatchInvalido(ValueError):
    """La cabecera If-Match no tiene el formato `"<versión>"`: 400."""


def etag(version: int) -> str:
    if type(version) is not int or version < 1:
        raise ValueError("La versión debe ser un entero mayor o igual que 1.")
    return f'"{version}"'


def version_de_if_match(valor: str | None) -> int:
    if valor is None or not valor.strip():
        raise FaltaIfMatch()
    coincidencia = _IF_MATCH.fullmatch(valor.strip())
    if coincidencia is None:
        raise IfMatchInvalido('If-Match debe ser el ETag recibido, p. ej. "3".')
    return int(coincidencia[1])
