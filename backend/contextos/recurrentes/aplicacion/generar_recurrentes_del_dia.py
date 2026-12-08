"""Caso de uso del ejecutor diario: generar los movimientos recurrentes de hoy (ADR 0023).

Para cada `diaDelMes` que toca hoy (el de hoy y, si es el último día del mes, hasta el 31),
marca el mes en cada recurrente de ese día. Cada marca nueva acaba en una transacción (outbox).

Es seguro ejecutarlo dos veces el mismo día, o reintentarlo tras un fallo a medias: la marca es
condicional (`ultimoMesGenerado < :mes`), así que un recurrente ya marcado no se vuelve a marcar,
y aunque el evento se repitiera, transacciones crea cada ID una sola vez (`TXID#`, ADR 0020).
"""

from dataclasses import dataclass
from datetime import date

from compartido.mes import Mes
from contextos.recurrentes.aplicacion.generacion import RepositorioDeGeneracion
from contextos.recurrentes.dominio.calendario import dias_a_procesar, fecha_en_el_mes


@dataclass(frozen=True, slots=True)
class ResultadoDelDia:
    candidatos: int
    generados: int


class GenerarRecurrentesDelDia:
    def __init__(self, repositorio: RepositorioDeGeneracion) -> None:
        self._repositorio = repositorio

    def ejecutar(self, hoy: date, correlation_id: str) -> ResultadoDelDia:
        """`hoy` es la fecha peninsular (decisión D5); la decide quien invoca."""
        mes = Mes.de_fecha(hoy)
        candidatos = generados = 0
        for dia in dias_a_procesar(hoy):
            fecha = fecha_en_el_mes(dia, mes)
            for candidato in self._repositorio.del_dia(dia):
                candidatos += 1
                if self._repositorio.marcar(candidato, dia, mes, fecha, correlation_id):
                    generados += 1
        return ResultadoDelDia(candidatos, generados)
