"""Identidad del usuario a partir de los claims del authorizer JWT (ADR 0011).

Pieza técnica común a todas las Lambdas de API: el usuario sale **siempre** del token
(`requestContext.authorizer.jwt.claims.sub`), nunca de una cabecera ni del cuerpo.

API Gateway ya ha comprobado la firma, el emisor, el cliente y la caducidad antes de invocar
la Lambda. Aquí va la defensa en profundidad:
- Que sea un **access token**: el ID token lo firma el mismo pool y también pasa el
  authorizer, pero es para el cliente, no para llamar a APIs.
- Que el `sub` tenga **forma de UUID**: acaba en la clave `USER#<sub>`, y una forma
  inesperada (mayúsculas, espacios, `#`) daría otra partición.

No depende de AWS: recibe los claims como un diccionario.
"""

import re
from collections.abc import Mapping
from typing import Any, Literal

# UUID en forma canónica (minúsculas y con guiones), sin exigir versión ni variante:
# Cognito no promete un UUID v4 en el sub, y exigirlo dejaría fuera a usuarios legítimos.
_FORMA_DE_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


# Por qué se rechaza. Va a los logs (CLAUDE.md 3.6); el valor del claim, nunca.
Motivo = Literal["sin-claims", "token-use", "sub"]


class NoAutenticado(Exception):
    """Falta la identidad o no es válida (401). `motivo` dice por qué, sin datos del token."""

    def __init__(self, motivo: Motivo) -> None:
        self.motivo: Motivo = motivo
        super().__init__(motivo)


def usuario_de_claims(claims: Mapping[str, Any] | None) -> str:
    """El `sub` de un access token de Cognito. Si no lo es, o el `sub` no sirve, NoAutenticado."""
    if not claims:
        raise NoAutenticado("sin-claims")
    if claims.get("token_use") != "access":
        raise NoAutenticado("token-use")
    sub = claims.get("sub")
    # fullmatch (y no `$`) para no aceptar un salto de línea al final.
    if not isinstance(sub, str) or _FORMA_DE_UUID.fullmatch(sub) is None:
        raise NoAutenticado("sub")
    return sub
