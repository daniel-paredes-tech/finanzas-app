"""Adaptador: las colas de fallidos del proyecto (`finanzas-…-fallidos`, ADR 0016 y 0027).

Las descubre por el nombre en vez de tener una lista: una cola de fallidos nueva entra sola.
Cuenta los mensajes visibles y los que están en vuelo (aproximados, como los da SQS).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_sqs.client import SQSClient

PREFIJO = "finanzas-"
SUFIJO = "-fallidos"


class ColasDeFallidosSQS:
    def __init__(self, cliente: SQSClient) -> None:
        self._cliente = cliente

    def con_mensajes(self) -> dict[str, int]:
        resultado: dict[str, int] = {}
        paginador = self._cliente.get_paginator("list_queues")
        for pagina in paginador.paginate(QueueNamePrefix=PREFIJO):
            for url in pagina.get("QueueUrls", []):
                nombre = url.rsplit("/", 1)[-1]
                if not nombre.endswith(SUFIJO):
                    continue
                atributos = self._cliente.get_queue_attributes(
                    QueueUrl=url,
                    AttributeNames=[
                        "ApproximateNumberOfMessages",
                        "ApproximateNumberOfMessagesNotVisible",
                    ],
                )["Attributes"]
                mensajes = int(atributos.get("ApproximateNumberOfMessages", "0")) + int(
                    atributos.get("ApproximateNumberOfMessagesNotVisible", "0")
                )
                if mensajes:
                    resultado[nombre] = mensajes
        return dict(sorted(resultado.items()))
