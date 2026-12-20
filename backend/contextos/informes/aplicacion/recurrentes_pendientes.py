"""Puerto: los importes de los recurrentes del mes que aún no se han generado (ADR 0021, B6).

Informes nunca leerá `REC#`. Los recurrentes existen desde la etapa 7, pero informes aún no
tiene su propia copia (escrita desde eventos de recurrentes): queda pendiente (D4 del ADR 0023,
"Pendiente" de `docs/estado.md`). Hasta entonces, el adaptador devuelve 0.
"""

from __future__ import annotations

from typing import Protocol

from compartido.mes import Mes


class RecurrentesPendientes(Protocol):
    def del_mes(self, usuario_id: str, mes: Mes) -> int:
        """Céntimos de los gastos recurrentes del mes todavía sin transacción (≥ 0)."""
        ...
