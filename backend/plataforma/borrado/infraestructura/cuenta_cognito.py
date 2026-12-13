"""Adaptador: la cuenta de la persona en el User Pool de Cognito (ADR 0011 y 0027).

Las operaciones de administración piden el `Username`, no el `sub`: se busca con `ListUsers` y
el filtro `sub = "<sub>"` (el `sub` ya viene validado como UUID: no puede romper el filtro).

- `desactivar`: `AdminDisableUser` (no puede entrar) y `AdminUserGlobalSignOut` (revoca sus
  refresh tokens). El access token ya emitido sigue valiendo hasta que caduca (1 h).
- `borrar`: `AdminDeleteUser`.
Si la cuenta no existe, no hacen nada: el borrado se puede repetir.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_cognito_idp.client import CognitoIdentityProviderClient


class CuentaCognito:
    def __init__(self, cliente: CognitoIdentityProviderClient, user_pool_id: str) -> None:
        self._cliente = cliente
        self._pool = user_pool_id

    def existe(self, usuario_id: str) -> bool:
        return self._nombre(usuario_id) is not None

    def desactivar(self, usuario_id: str) -> None:
        nombre = self._nombre(usuario_id)
        if nombre is None:
            return
        self._cliente.admin_disable_user(UserPoolId=self._pool, Username=nombre)
        self._cliente.admin_user_global_sign_out(UserPoolId=self._pool, Username=nombre)

    def borrar(self, usuario_id: str) -> None:
        nombre = self._nombre(usuario_id)
        if nombre is None:
            return
        self._cliente.admin_delete_user(UserPoolId=self._pool, Username=nombre)

    def _nombre(self, usuario_id: str) -> str | None:
        usuarios = self._cliente.list_users(
            UserPoolId=self._pool, Filter=f'sub = "{usuario_id}"', Limit=1
        ).get("Users", [])
        return usuarios[0]["Username"] if usuarios else None
