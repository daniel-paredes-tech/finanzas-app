"""El mes que se resume: el anterior al de `hoy` (la fecha en la España peninsular, ADR 0026).

El Scheduler lo lanza el día 1, pero un reintento o una ejecución a mano otro día del mes
resumen el mismo mes: la marca condicional evita un segundo email.
"""

from datetime import date

from compartido.mes import Mes


def mes_a_resumir(hoy: date) -> Mes:
    return Mes.de_fecha(hoy).desplazar(-1)
