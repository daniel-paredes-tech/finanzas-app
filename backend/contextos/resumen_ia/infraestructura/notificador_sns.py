"""Adaptador del puerto Notificador: email por el tema SNS `finanzas-avisos` (ADR 0022 y 0026).

El mismo tema y las mismas suscripciones que los avisos de presupuestos: cada suscripción de
email lleva una *filter policy* sobre `usuarioId`, así que el mensaje solo llega a esa persona.
**Una suscripción sin filtro recibiría los resúmenes de todos** (lo vigila la prueba E2E).

Si SNS no responde a tiempo o la conexión se corta tras enviar la petición, no se sabe si el
mensaje salió: `EnvioIncierto` (y el caso de uso deja la marca). Por lo mismo, el cliente se
crea **sin reintentos** (`dependencias.py`): botocore reintentaría un timeout de lectura y
podría publicar dos veces. Un error de SNS o no poder conectar significa que no salió.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from botocore.exceptions import ConnectionClosedError, ReadTimeoutError

from contextos.resumen_ia.aplicacion.notificador import EnvioIncierto
from contextos.resumen_ia.dominio.comentario import Comentario
from contextos.resumen_ia.dominio.resumen_del_mes import ResumenDelMes
from contextos.resumen_ia.infraestructura.texto_del_email import asunto, cuerpo

if TYPE_CHECKING:
    from mypy_boto3_sns.client import SNSClient

ATRIBUTO_USUARIO = "usuarioId"


class NotificadorSNS:
    def __init__(self, cliente: SNSClient, arn_tema: str) -> None:
        self._cliente = cliente
        self._arn_tema = arn_tema

    def enviar(
        self, usuario_id: str, resumen: ResumenDelMes, comentario: Comentario | None
    ) -> None:
        try:
            self._cliente.publish(
                TopicArn=self._arn_tema,
                Subject=asunto(resumen),
                Message=cuerpo(resumen, comentario),
                MessageAttributes={
                    ATRIBUTO_USUARIO: {"DataType": "String", "StringValue": usuario_id}
                },
            )
        except (ReadTimeoutError, ConnectionClosedError):
            raise EnvioIncierto("SNS no confirmó el envío.") from None
