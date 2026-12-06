"""Eventos de API Gateway HTTP API (payload 2.0) para invocar el handler en los tests."""

import base64
import json
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode
from uuid import uuid4

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
# Un JWT ficticio: no se valida (eso lo hace API Gateway), solo sirve para comprobar que el
# token que llega en la cabecera no acaba en los logs.
TOKEN = "eyJraWQiOiJmaWN0aWNpbyJ9.eyJzdWIiOiJmaWN0aWNpbyJ9.firma-ficticia-del-token"


def claims_de_acceso(usuario: str) -> dict[str, str]:
    """Claims de un access token de Cognito, como los entrega HTTP API (todo texto)."""
    return {
        "sub": usuario,
        "token_use": "access",
        "client_id": "cliente-de-prueba",
        "iss": "https://cognito-idp.eu-south-2.amazonaws.com/eu-south-2_prueba",
        "scope": "aws.cognito.signin.user.admin",
        "username": usuario,
        "exp": "1796295600",
        "iat": "1796292000",
    }


def evento(
    metodo: str,
    ruta: str,
    *,
    cuerpo: Any = None,
    cuerpo_crudo: str | None = None,
    cabeceras: dict[str, str] | None = None,
    query: dict[str, str] | None = None,
    usuario: str | None = USUARIO,
    claims: dict[str, str] | None = None,
    en_base64: bool = False,
) -> dict[str, Any]:
    """Un evento de HTTP API tras pasar el authorizer JWT.

    Con `usuario`, los claims de su access token; con `claims`, esos tal cual (p. ej. los de
    un ID token). Con `usuario=None` y sin `claims`, un evento sin authorizer.
    """
    if claims is None and usuario is not None:
        claims = claims_de_acceso(usuario)
    todas = {"content-type": "application/json"}
    if claims is not None:
        todas["authorization"] = f"Bearer {TOKEN}"
    todas |= {nombre.lower(): valor for nombre, valor in (cabeceras or {}).items()}
    autorizacion: dict[str, Any] = {}
    if claims is not None:
        autorizacion["authorizer"] = {"jwt": {"claims": claims, "scopes": None}}
    if cuerpo_crudo is None and cuerpo is not None:
        cuerpo_crudo = json.dumps(cuerpo)
    if en_base64 and cuerpo_crudo is not None:
        # API Gateway entrega así los cuerpos que no reconoce como texto.
        cuerpo_crudo = base64.b64encode(cuerpo_crudo.encode("utf-8")).decode("ascii")
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": ruta,
        "rawQueryString": urlencode(query or {}),
        "headers": todas,
        "queryStringParameters": query,
        "requestContext": {
            **autorizacion,
            "accountId": "123456789012",
            "apiId": "api-id",
            "domainName": "api-id.execute-api.eu-south-2.amazonaws.com",
            "http": {
                "method": metodo,
                "path": ruta,
                "protocol": "HTTP/1.1",
                "sourceIp": "192.0.2.1",
                "userAgent": "pytest",
            },
            "requestId": str(uuid4()),
            "routeKey": "$default",
            "stage": "$default",
            "time": "03/Dec/2026:10:00:00 +0000",
            "timeEpoch": 1796292000000,
        },
        "body": cuerpo_crudo,
        "isBase64Encoded": en_base64,
    }


@dataclass
class Respuesta:
    status: int
    cabeceras: dict[str, str]
    cuerpo: Any

    @classmethod
    def de(cls, crudo: dict[str, Any]) -> "Respuesta":
        texto = crudo.get("body") or ""
        return cls(
            status=crudo["statusCode"],
            cabeceras={k.lower(): v for k, v in (crudo.get("headers") or {}).items()},
            cuerpo=json.loads(texto) if texto else None,
        )
