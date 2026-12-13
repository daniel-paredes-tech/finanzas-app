"""La entrada de `finanzas-generador-resumen-ia` (ADR 0026).

- El Scheduler la invoca el día 1 con `{}`: se resume el mes anterior.
- La prueba E2E (o una ejecución a mano) puede pasar `{"mes": "YYYY-MM"}`.
Cualquier otra cosa es `PeticionNoValida` y no se envía nada.
"""

from collections.abc import Mapping

from compartido.mes import Mes, MesInvalido


class PeticionNoValida(ValueError):
    """La entrada no es `{}` ni `{"mes": "YYYY-MM"}`."""


def leer_mes(evento: object) -> Mes | None:
    if not isinstance(evento, Mapping) or not set(evento) <= {"mes"}:
        raise PeticionNoValida('Se espera {} o {"mes": "YYYY-MM"}.')
    if "mes" not in evento:
        return None
    try:
        return Mes.desde_texto(evento["mes"])
    except MesInvalido:
        raise PeticionNoValida("mes no válido.") from None
