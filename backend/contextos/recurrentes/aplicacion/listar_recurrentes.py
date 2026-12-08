"""Caso de uso: listar los recurrentes del usuario, como se ven en la pantalla.

Orden: por `diaDelMes` y, a igual día, por nombre sin distinguir mayúsculas. El `id` desempata
para que el orden sea siempre el mismo.
"""

from contextos.recurrentes.aplicacion.repositorio import RepositorioDeRecurrentes
from contextos.recurrentes.dominio.recurrente import Recurrente

# Lectura acotada con margen sobre el límite blando de 30 (ADR 0023): si dos altas a la vez
# dejaron alguno más, se siguen viendo y se pueden borrar.
TOPE_DE_LECTURA = 40


class ListarRecurrentes:
    def __init__(self, repositorio: RepositorioDeRecurrentes) -> None:
        self._repositorio = repositorio

    def ejecutar(self, usuario_id: str) -> list[Recurrente]:
        recurrentes = self._repositorio.listar(usuario_id, limite=TOPE_DE_LECTURA)
        return sorted(
            recurrentes, key=lambda r: (r.datos.dia_del_mes, r.datos.nombre.casefold(), r.id)
        )
