"""Adaptador del puerto Notificador: email por el tema SNS `finanzas-avisos` (ADR 0022, D1).

Un solo tema para todas las personas. Cada suscripción de email lleva una *filter policy*
sobre el atributo `usuarioId`, así que el mensaje solo llega a la dirección de esa persona.
**Una suscripción sin filtro recibiría los avisos de todos**: `scripts/probar-presupuestos.sh`
comprueba que cada suscripción confirmada tiene un filtro con exactamente un `usuarioId` y alcance
`MessageAttributes` (revisión de seguridad de la etapa 7, B1).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from contextos.presupuestos.dominio.aviso import AvisoDePresupuesto
from contextos.presupuestos.infraestructura.texto_del_aviso import asunto, cuerpo

if TYPE_CHECKING:
    from mypy_boto3_sns.client import SNSClient

ATRIBUTO_USUARIO = "usuarioId"


class NotificadorSNS:
    def __init__(self, cliente: SNSClient, arn_tema: str) -> None:
        self._cliente = cliente
        self._arn_tema = arn_tema

    def enviar(self, usuario_id: str, aviso: AvisoDePresupuesto) -> None:
        self._cliente.publish(
            TopicArn=self._arn_tema,
            Subject=asunto(aviso),
            Message=cuerpo(aviso),
            MessageAttributes={ATRIBUTO_USUARIO: {"DataType": "String", "StringValue": usuario_id}},
        )
