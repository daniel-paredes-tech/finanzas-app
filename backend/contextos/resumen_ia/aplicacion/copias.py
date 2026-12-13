"""Puerto de las copias de los resúmenes mensuales (ADR 0026, D1 y D2).

Resumen-ia no lee los `SUMMARY#` de informes: guarda su propia copia desde el evento. Como los
eventos pueden llegar repetidos o desordenados, solo una versión mayor que la guardada la cambia.
"""

from collections.abc import Iterator
from typing import Protocol

from compartido.mes import Mes
from contextos.resumen_ia.dominio.cifras_del_mes import CifrasDelMes


class CopiasDeResumen(Protocol):
    def guardar(self, usuario_id: str, cifras: CifrasDelMes, version_resumen: int) -> bool:
        """True si la copia ha cambiado; False si el evento era repetido o atrasado."""
        ...

    def obtener(self, usuario_id: str, mes: Mes) -> CifrasDelMes | None: ...

    def usuarios_del_mes(self, mes: Mes) -> Iterator[str]:
        """Las personas con copia de ese mes (D2: a quién escribir el día 1)."""
        ...
