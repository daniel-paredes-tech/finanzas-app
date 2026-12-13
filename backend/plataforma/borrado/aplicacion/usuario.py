"""El `sub` de la persona a borrar (ADR 0027).

Se exige la forma exacta de un `sub` de Cognito (UUID en minúsculas) **antes** de tocar nada:
con un texto vacío o un prefijo, `<sub>/` dejaría de ser una carpeta exacta en S3 y `USER#<sub>`
seguiría siendo exacto, pero el filtro de Cognito o el de SNS no.
"""

import re

_SUB = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class UsuarioNoValido(ValueError):
    """No es un `sub` de Cognito."""


def validar_usuario(texto: object) -> str:
    if not isinstance(texto, str) or not _SUB.fullmatch(texto):
        raise UsuarioNoValido("Se espera el sub de Cognito (UUID en minúsculas).")
    return texto
