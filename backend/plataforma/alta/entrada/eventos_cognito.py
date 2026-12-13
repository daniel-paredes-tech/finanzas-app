"""Lectura de los eventos de los triggers de Cognito (contratos/cognito/). Solo traduce.

Lo que no tiene la forma esperada es un `EventoIlegible`: Cognito nunca debería enviarlo, y el
mensaje no lleva valores del evento (emails, códigos).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from compartido.ids import es_sub
from plataforma.alta.dominio.errores import Origen

REGISTRO_DESDE_LA_WEB = "PreSignUp_SignUp"
REGISTRO_POR_EL_ADMINISTRADOR = "PreSignUp_AdminCreateUser"
CONFIRMACION_DEL_REGISTRO = "PostConfirmation_ConfirmSignUp"


class EventoIlegible(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Confirmacion:
    usuario_id: str
    email: str


def origen(evento: Mapping[str, Any]) -> str:
    valor = evento.get("triggerSource")
    if not isinstance(valor, str):
        raise EventoIlegible("Evento de Cognito sin triggerSource.")
    return valor


def origen_del_registro(evento: Mapping[str, Any]) -> Origen:
    return {
        REGISTRO_DESDE_LA_WEB: Origen.WEB,
        REGISTRO_POR_EL_ADMINISTRADOR: Origen.ADMINISTRADOR,
    }.get(origen(evento), Origen.OTRO)


def del_pool(evento: Mapping[str, Any], id_pool: str) -> None:
    """Solo se atiende al User Pool configurado (defensa en profundidad: el permiso de invocación
    ya lo limita)."""
    if evento.get("userPoolId") != id_pool:
        raise EventoIlegible("Evento de otro User Pool.")


def codigo_de_invitacion(evento: Mapping[str, Any]) -> object:
    """El código que escribió la persona, tal como llega (lo valida el caso de uso)."""
    peticion = evento.get("request")
    datos = peticion.get("validationData") if isinstance(peticion, Mapping) else None
    return datos.get("codigoInvitacion") if isinstance(datos, Mapping) else None


def confirmacion(evento: Mapping[str, Any]) -> Confirmacion:
    peticion = evento.get("request")
    atributos = peticion.get("userAttributes") if isinstance(peticion, Mapping) else None
    if not isinstance(atributos, Mapping):
        raise EventoIlegible("Confirmación sin atributos.")
    sub, email = atributos.get("sub"), atributos.get("email")
    if not es_sub(sub) or not isinstance(email, str) or "@" not in email:
        raise EventoIlegible("Confirmación sin sub o sin email válidos.")
    return Confirmacion(usuario_id=sub, email=email)
