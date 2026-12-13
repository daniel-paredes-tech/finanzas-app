"""Adaptador: el hash del código de invitación, en un parámetro `String` de SSM (estándar,
gratis). No es un secreto: es el hash de un código con unos 79 bits de azar (ADR 0030).

Se guarda en memoria **60 segundos** (revisión de seguridad del mantenimiento 03, R3): una ráfaga de
intentos de registro no hace una lectura de SSM cada uno (SSM estándar tiene un límite de
peticiones por segundo para toda la cuenta). A cambio, un código nuevo o `apagar-app.sh` tardan
hasta un minuto en aplicarse.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from mypy_boto3_ssm.client import SSMClient

SEGUNDOS_EN_MEMORIA = 60.0


class HashEnSSM:
    def __init__(
        self,
        cliente: SSMClient,
        nombre: str,
        reloj: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cliente = cliente
        self._nombre = nombre
        self._reloj = reloj
        self._leido: tuple[float, str | None] | None = None

    def leer(self) -> str | None:
        ahora = self._reloj()
        if self._leido is not None and ahora - self._leido[0] < SEGUNDOS_EN_MEMORIA:
            return self._leido[1]
        try:
            valor = self._cliente.get_parameter(Name=self._nombre)["Parameter"].get("Value")
        except self._cliente.exceptions.ParameterNotFound:
            valor = None
        self._leido = (ahora, valor)
        return valor
