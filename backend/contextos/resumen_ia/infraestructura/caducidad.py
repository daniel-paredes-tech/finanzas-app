"""Cuándo caducan (TTL `expiraEn`) la copia y la marca de un mes (ADR 0026).

El día 1 del **tercer** mes siguiente: la copia de noviembre sirve para el email de noviembre
(01/12) y para comparar en el de diciembre (01/01); la marca, para que los reintentos de
diciembre no repitan el email. A partir del 01/02 ninguna hace falta (minimización).
"""

from datetime import UTC, datetime

from compartido.mes import Mes


def expira_en(mes: Mes) -> int:
    """Segundos desde epoch del día 1 del tercer mes siguiente, en UTC."""
    caducidad = mes.desplazar(3)
    return int(datetime(caducidad.anio, caducidad.numero, 1, tzinfo=UTC).timestamp())
