"""Caso de uso: crear un recurrente, con un máximo por usuario (ADR 0023).

El máximo es un límite **blando**: se cuentan las que hay y luego se escribe, así que dos
altas a la vez desde dos dispositivos podrían dejar alguna más. Es una protección contra el
abuso, no una regla contable; el listado lee con margen (`TOPE_DE_LECTURA`).
"""

from contextos.recurrentes.aplicacion.reloj import Reloj
from contextos.recurrentes.aplicacion.repositorio import RepositorioDeRecurrentes
from contextos.recurrentes.dominio.datos_recurrente import DatosRecurrente
from contextos.recurrentes.dominio.errores import LimiteDeRecurrentesAlcanzado
from contextos.recurrentes.dominio.recurrente import MAX_RECURRENTES_POR_USUARIO, Recurrente


class CrearRecurrente:
    def __init__(self, repositorio: RepositorioDeRecurrentes, reloj: Reloj) -> None:
        self._repositorio = repositorio
        self._reloj = reloj

    def ejecutar(self, usuario_id: str, id_: str, datos: DatosRecurrente) -> Recurrente:
        """El `id` lo genera el cliente. Si ya existe, `RecurrenteYaExiste` (no duplica)."""
        recurrente = Recurrente.crear(id_, datos, self._reloj())
        existentes = self._repositorio.listar(usuario_id, limite=MAX_RECURRENTES_POR_USUARIO)
        # Si este ya existe, decide el repositorio (reintento o conflicto), no el límite.
        if len(existentes) >= MAX_RECURRENTES_POR_USUARIO and all(p.id != id_ for p in existentes):
            raise LimiteDeRecurrentesAlcanzado()
        self._repositorio.crear(usuario_id, recurrente)
        return recurrente
