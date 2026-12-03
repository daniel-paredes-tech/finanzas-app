"""Tests de la identidad del usuario a partir de los claims del authorizer JWT (ADR 0011).

API Gateway ya ha comprobado la firma, el emisor, el cliente y la caducidad del token. Aquí
se prueba la defensa en profundidad: que sea un access token y que el `sub` sirva de clave.
"""

from typing import Any

import pytest

from compartido.identidad import NoAutenticado, usuario_de_claims

SUB = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"


def claims_de_acceso(**cambios: Any) -> dict[str, Any]:
    """Los claims de un access token de Cognito tal como los entrega HTTP API (todo texto)."""
    base: dict[str, Any] = {
        "sub": SUB,
        "token_use": "access",
        "client_id": "cliente-de-prueba",
        "iss": "https://cognito-idp.eu-south-2.amazonaws.com/eu-south-2_prueba",
        "scope": "aws.cognito.signin.user.admin",
        "username": SUB,
        "exp": "1796295600",
        "iat": "1796292000",
    }
    return base | cambios


def test_el_usuario_es_el_sub_de_un_access_token() -> None:
    assert usuario_de_claims(claims_de_acceso()) == SUB


@pytest.mark.parametrize(
    "sub",
    [
        # Con la forma de los sub reales del pool (etapa 3): versión 7, no 4...
        "e4b8d4a8-b0d1-7035-91c2-3d4e5f6a7b8c",
        # ...y a veces ni la variante del RFC (8, 9, a o b): aquí, "f".
        "a1c2e3f4-50b1-7022-fd34-5e6f7a8b9c0d",
    ],
)
def test_el_sub_no_tiene_que_ser_un_uuid_v4(sub: str) -> None:
    # Cognito no promete la versión del UUID: exigir v4 dejaría fuera a usuarios legítimos.
    assert usuario_de_claims(claims_de_acceso(sub=sub)) == sub


@pytest.mark.parametrize(
    ("caso", "claims"),
    [
        ("sin authorizer", None),
        ("claims vacíos", {}),
        # El ID token también lo firma el pool y pasa el authorizer, pero no es para APIs.
        ("ID token", claims_de_acceso(token_use="id")),
        ("sin token_use", {k: v for k, v in claims_de_acceso().items() if k != "token_use"}),
        ("token_use en mayúsculas", claims_de_acceso(token_use="ACCESS")),
    ],
)
def test_solo_vale_un_access_token(caso: str, claims: dict[str, Any] | None) -> None:
    with pytest.raises(NoAutenticado):
        usuario_de_claims(claims)


@pytest.mark.parametrize(
    "sub",
    [
        None,
        "",
        "no-es-un-uuid",
        12345,
        # Mayúsculas: "ABC" y "abc" serían dos particiones distintas en DynamoDB.
        SUB.upper(),
        f"{SUB}\n",
        f" {SUB}",
        # Un sub que cambiara la forma de la clave USER#<sub>.
        f"{SUB}#TX",
    ],
)
def test_el_sub_debe_tener_forma_de_uuid(sub: Any) -> None:
    with pytest.raises(NoAutenticado):
        usuario_de_claims(claims_de_acceso(sub=sub))


@pytest.mark.parametrize(
    ("claims", "motivo"),
    [
        (None, "sin-claims"),
        ({}, "sin-claims"),
        (claims_de_acceso(token_use="id"), "token-use"),
        (claims_de_acceso(sub="no-es-un-uuid"), "sub"),
    ],
)
def test_el_rechazo_dice_el_motivo_sin_el_valor(claims: dict[str, Any] | None, motivo: str) -> None:
    # El motivo va a los logs (CLAUDE.md 3.6); el valor del claim, nunca (privacidad).
    with pytest.raises(NoAutenticado) as rechazo:
        usuario_de_claims(claims)

    assert rechazo.value.motivo == motivo
    assert str(rechazo.value) == motivo


def test_sin_sub_no_hay_usuario_aunque_haya_username() -> None:
    # Solo cuenta el sub: es inmutable y único; el username podría no serlo.
    claims = {k: v for k, v in claims_de_acceso().items() if k != "sub"}
    assert claims["username"] == SUB  # el test mira donde un fallo lo encontraría

    with pytest.raises(NoAutenticado):
        usuario_de_claims(claims)
