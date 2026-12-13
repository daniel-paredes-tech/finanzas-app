"""Caso de uso: guardar la copia de un resumen mensual recibido por evento (ADR 0026, D1).

Naturalmente idempotente: el repositorio solo escribe si la versión del resumen es mayor que
la guardada, así que un evento repetido o atrasado no cambia nada (sin ítems `EVENTO#`).
"""

from contextos.resumen_ia.aplicacion.copias import CopiasDeResumen
from contextos.resumen_ia.dominio.cifras_del_mes import CifrasDelMes


class GuardarCopiaDelResumen:
    def __init__(self, copias: CopiasDeResumen) -> None:
        self._copias = copias

    def ejecutar(self, usuario_id: str, cifras: CifrasDelMes, version_resumen: int) -> bool:
        """True si la copia ha cambiado."""
        return self._copias.guardar(usuario_id, cifras, version_resumen)
