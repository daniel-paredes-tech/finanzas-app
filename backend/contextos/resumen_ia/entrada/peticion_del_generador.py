"""La entrada de `finanzas-generador-resumen-ia` (ADR 0026).

- El Scheduler la invoca el día 1 con `{"programadoPara": "<aws.scheduler.scheduled-time>"}`:
  se resume el mes anterior al de la hora **programada** (en la España peninsular). Así un
  reintento, o un mensaje reinyectado desde la cola de fallidos otro día, resume el mismo mes
  (revisión de arquitectura de la etapa 9, R2).
- La prueba E2E (o una ejecución a mano) puede pasar `{"mes": "YYYY-MM"}`.
- `{}`: el mes anterior al de hoy.
Cualquier otra cosa (las dos claves a la vez, claves desconocidas, un instante sin zona horaria)
es `PeticionNoValida` y no se envía nada.
"""

from collections.abc import Mapping
from datetime import datetime

from compartido.hora_peninsular import fecha_peninsular
from compartido.mes import Mes, MesInvalido
from contextos.resumen_ia.dominio.mes_a_resumir import mes_a_resumir


class PeticionNoValida(ValueError):
    """La entrada no es `{}`, `{"mes": "YYYY-MM"}` ni `{"programadoPara": "<instante>"}`."""


def leer_mes(evento: object) -> Mes | None:
    if not isinstance(evento, Mapping) or not set(evento) <= {"mes", "programadoPara"}:
        raise PeticionNoValida('Se espera {}, {"mes": "YYYY-MM"} o {"programadoPara": ...}.')
    if len(evento) > 1:
        raise PeticionNoValida("mes y programadoPara no van juntos.")
    if "programadoPara" in evento:
        return mes_a_resumir(fecha_peninsular(_instante(evento["programadoPara"])))
    if "mes" not in evento:
        return None
    try:
        return Mes.desde_texto(evento["mes"])
    except MesInvalido:
        raise PeticionNoValida("mes no válido.") from None


def _instante(valor: object) -> datetime:
    if not isinstance(valor, str):
        raise PeticionNoValida("programadoPara no válido.")
    try:
        instante = datetime.fromisoformat(valor)
    except ValueError:
        raise PeticionNoValida("programadoPara no válido.") from None
    if instante.tzinfo is None:
        raise PeticionNoValida("programadoPara debe llevar zona horaria.")
    return instante
