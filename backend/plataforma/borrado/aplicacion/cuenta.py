"""Puerto: la cuenta de la persona en Cognito (ADR 0011 y 0027)."""

from typing import Protocol


class CuentaDelUsuario(Protocol):
    def existe(self, usuario_id: str) -> bool: ...

    def desactivar(self, usuario_id: str) -> None:
        """Impide entrar y cierra sus sesiones (revoca los refresh tokens).

        Un access token ya emitido sigue valiendo hasta que caduca (1 h): el authorizer JWT de
        API Gateway lo valida sin preguntar a Cognito. No hace nada si la cuenta no existe.
        """
        ...

    def borrar(self, usuario_id: str) -> None:
        """No hace nada si la cuenta no existe."""
        ...
