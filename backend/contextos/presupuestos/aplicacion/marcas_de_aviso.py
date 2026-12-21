"""Puerto de las marcas de aviso: "ya se avisó de esta categoría este mes" (ADR 0022).

La marca se escribe **antes** de enviar, con una escritura condicional (CLAUDE.md 3.5): de dos
entregas del mismo evento, solo una consigue marcar y solo esa envía.
"""

from typing import Protocol

from compartido.mes import Mes
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto


class MarcasDeAviso(Protocol):
    def marcar(self, usuario_id: str, categoria: CategoriaGasto, mes: Mes) -> bool:
        """True si la marca es nueva (hay que avisar); False si ya estaba."""
        ...

    def desmarcar(self, usuario_id: str, categoria: CategoriaGasto, mes: Mes) -> None:
        """Quita la marca (si el envío ha fallado), para que un reintento vuelva a avisar."""
        ...


class MarcasDeAvisoConsultables(MarcasDeAviso, Protocol):
    """Las marcas, también para exportarlas (mejora 05, plan 6 R3)."""

    def ultimo_aviso_desde(
        self, usuario_id: str, categoria: CategoriaGasto, desde: Mes
    ) -> Mes | None:
        """El mes de la marca más reciente de esa categoría que no sea anterior a `desde`."""
        ...
