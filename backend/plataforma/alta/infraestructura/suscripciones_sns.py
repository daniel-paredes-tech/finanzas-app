"""Adaptador: suscribir un email a `finanzas-avisos` con el filtro de su `sub` (ADR 0022).

El filtro es el mismo que pone `scripts/invitar-persona.sh` y el que reconoce el borrado
(`plataforma/borrado/infraestructura/suscripciones_sns.py`): `{"usuarioId": ["<sub>"]}` sobre los
atributos del mensaje. SNS no duplica: suscribir otra vez el mismo email con los mismos
atributos devuelve la suscripción que ya había.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_sns.client import SNSClient


class SuscripcionesSNS:
    def __init__(self, cliente: SNSClient, arn_tema: str) -> None:
        self._cliente = cliente
        self._arn_tema = arn_tema

    def suscribir(self, email: str, usuario_id: str) -> None:
        self._cliente.subscribe(
            TopicArn=self._arn_tema,
            Protocol="email",
            Endpoint=email,
            Attributes={
                # Compacto, como el `tojson` de invitar-persona.sh: SNS solo devuelve la
                # suscripción que ya existe si los atributos coinciden.
                "FilterPolicy": json.dumps({"usuarioId": [usuario_id]}, separators=(",", ":")),
                "FilterPolicyScope": "MessageAttributes",
            },
        )
