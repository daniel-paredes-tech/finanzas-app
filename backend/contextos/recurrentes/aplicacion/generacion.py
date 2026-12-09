"""Puerto de la generación mensual: buscar los recurrentes de un día y marcar su mes (ADR 0023).

La marca es lo que crea la transacción: de su escritura sale (outbox por Streams) el evento
`TransaccionSolicitada` con el ID `REC-<id>-<YYYY-MM>` (ADR 0005). Por eso `marcar` debe ser una
**escritura condicional**: solo una de dos ejecuciones del mismo día consigue marcar.
"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol

from compartido.mes import Mes


@dataclass(frozen=True, slots=True)
class Candidato:
    """Un recurrente con ese `diaDelMes`, según el índice (que puede ir algo atrasado)."""

    usuario_id: str
    id: str


class RepositorioDeGeneracion(Protocol):
    def del_dia(self, dia_del_mes: int) -> list[Candidato]:
        """Los recurrentes de todas las personas con ese `diaDelMes`."""
        ...

    def marcar(
        self,
        candidato: Candidato,
        dia_del_mes: int,
        mes: Mes,
        fecha: date,
        correlation_id: str,
        creado_hasta: datetime,
    ) -> bool:
        """Marca `mes` como generado, con `fecha` y la versión siguiente. True si ha marcado.

        Solo marca si el recurrente sigue existiendo, está activo, su `diaDelMes` sigue siendo
        `dia_del_mes` (el índice pudo ir atrasado), su último mes generado es anterior a `mes`
        (o no tiene) y **se creó no después de `creado_hasta`**: así una ejecución de un día
        pasado no genera un recurrente que aún no existía ese día (revisión de seguridad de la
        etapa 7, R1). Si no, False: no es un error.
        """
        ...
