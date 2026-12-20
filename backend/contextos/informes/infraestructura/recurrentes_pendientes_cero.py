"""Adaptador provisional de `RecurrentesPendientes` (ADR 0021, B6): siempre 0.

Los recurrentes existen desde la etapa 7, pero informes aún no tiene su copia (pendiente: D4 del
ADR 0023, "Pendiente" de `docs/estado.md`). Cuando la tenga, se sustituye por un adaptador que la
lea, sin tocar el dominio ni los casos de uso.
"""

from __future__ import annotations

from compartido.mes import Mes


class SinRecurrentesTodavia:
    def del_mes(self, usuario_id: str, mes: Mes) -> int:
        return 0
