"""La forma de una etiqueta ya normalizada (la normaliza transacciones; docs/modelo-datos.md).

Informes no la normaliza: solo comprueba que llega con la forma del contrato, porque va dentro
de la clave `TAG#<etiqueta>#...` y un `#` la rompería.
"""

import re

from contextos.informes.dominio.errores import MovimientoInvalido

_ETIQUETA = re.compile(r"[a-z0-9ñáéíóúü](?:[a-z0-9ñáéíóúü-]{0,28}[a-z0-9ñáéíóúü])?")


def validar_etiqueta(etiqueta: object) -> str:
    if not isinstance(etiqueta, str) or not _ETIQUETA.fullmatch(etiqueta):
        raise MovimientoInvalido("Etiqueta con una forma no válida.")
    return etiqueta
