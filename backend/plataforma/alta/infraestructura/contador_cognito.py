"""Adaptador: cuántas cuentas hay en el User Pool (`ListUsers`, página a página).

Cuenta todas, también las `UNCONFIRMED`: una cuenta a medio crear también ocupa plaza. Sin
atributos (`AttributesToGet=[]`): solo hace falta contarlas, no los emails.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from mypy_boto3_cognito_idp.client import CognitoIdentityProviderClient


class ContadorCognito:
    def __init__(self, cliente: CognitoIdentityProviderClient, id_pool: str) -> None:
        self._cliente = cliente
        self._id_pool = id_pool

    def contar(self) -> int:
        argumentos: dict[str, Any] = {"UserPoolId": self._id_pool, "AttributesToGet": []}
        total = 0
        while True:
            respuesta = self._cliente.list_users(**argumentos)
            total += len(respuesta.get("Users", []))
            siguiente = respuesta.get("PaginationToken")
            if not siguiente:
                return total
            argumentos["PaginationToken"] = siguiente
