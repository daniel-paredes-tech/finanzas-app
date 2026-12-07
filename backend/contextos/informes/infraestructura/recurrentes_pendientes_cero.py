"""Adaptador provisional de `RecurrentesPendientes` (ADR 0021, B6): siempre 0.

Hasta la etapa 7 no hay recurrentes. Entonces se sustituye por un adaptador que lea la copia de
los recurrentes que mantenga informes, sin tocar el dominio ni los casos de uso.
"""

from __future__ import annotations

from compartido.mes import Mes


class SinRecurrentesTodavia:
    def del_mes(self, usuario_id: str, mes: Mes) -> int:
        return 0
