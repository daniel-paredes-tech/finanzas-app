"""Adaptador: las suscripciones de email de `finanzas-avisos` (ADR 0022 y 0027).

Recorre las suscripciones del tema y lee la *filter policy* de cada una:

- `{"usuarioId": ["<sub>"]}` exacto → propia (se da de baja).
- Un filtro con ese `sub` y alguno más → compartida (solo se avisa).
- Sin filtro → recibiría los avisos de todos (solo se avisa: no debería existir).
- Un filtro cuyos valores no son todos textos (`{"exists": true}`, `{"prefix": ""}`...) → no
  estándar: podría dejar pasar los de todos (solo se avisa).
- `PendingConfirmation` → sin ARN real: no se puede leer ni dar de baja. SNS las borra solas
  si nadie las confirma.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from plataforma.borrado.aplicacion.suscripciones import SuscripcionesEncontradas

if TYPE_CHECKING:
    from mypy_boto3_sns.client import SNSClient

ATRIBUTO_USUARIO = "usuarioId"
PENDIENTE = "PendingConfirmation"


class SuscripcionesSNS:
    def __init__(self, cliente: SNSClient, arn_tema: str) -> None:
        self._cliente = cliente
        self._arn_tema = arn_tema

    def buscar(self, usuario_id: str) -> SuscripcionesEncontradas:
        propias: list[str] = []
        compartidas = sin_filtro = pendientes = no_estandar = 0
        for arn in self._arns():
            if arn == PENDIENTE:
                pendientes += 1
                continue
            usuarios = self._usuarios_del_filtro(arn)
            if usuarios is None:
                sin_filtro += 1
            elif not all(isinstance(valor, str) for valor in usuarios):
                no_estandar += 1
            elif usuarios == [usuario_id]:
                propias.append(arn)
            elif usuario_id in usuarios:
                compartidas += 1
        return SuscripcionesEncontradas(
            tuple(propias), compartidas, sin_filtro, pendientes, no_estandar
        )

    def dar_de_baja(self, arn: str) -> None:
        self._cliente.unsubscribe(SubscriptionArn=arn)

    def _arns(self) -> list[str]:
        paginador = self._cliente.get_paginator("list_subscriptions_by_topic")
        return [
            suscripcion["SubscriptionArn"]
            for pagina in paginador.paginate(TopicArn=self._arn_tema)
            for suscripcion in pagina.get("Subscriptions", [])
        ]

    def _usuarios_del_filtro(self, arn: str) -> list[object] | None:
        """Los valores de `usuarioId` del filtro, o None si no tiene filtro por usuario."""
        atributos = self._cliente.get_subscription_attributes(SubscriptionArn=arn)["Attributes"]
        filtro = atributos.get("FilterPolicy")
        if not filtro:
            return None
        valores = json.loads(filtro).get(ATRIBUTO_USUARIO)
        return valores if isinstance(valores, list) else None
