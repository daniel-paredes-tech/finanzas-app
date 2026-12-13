"""La fecha de un ticket tal como sale impresa, interpretada siempre como día/mes/año (ADR 0025).

La IA copia el texto y la interpretación es nuestra: cuando el modelo convertía la fecha, leyó
05/12/2026 como el 12 de mayo (prueba del 10/12/2026). Lo que no es una fecha creíble se
descarta (`None`) y la persona la escribe en la revisión: mejor un hueco que una fecha mala.
"""

import re
from datetime import date, timedelta

# [0-9] y no \d: \d también acepta cifras de otros alfabetos. La hora detrás es opcional.
_HORA = r"(?:\s+[0-9]{1,2}:[0-9]{2}(?::[0-9]{2})?)?"
_DIA_MES_ANO = re.compile(rf"([0-9]{{1,2}})([/.-])([0-9]{{1,2}})\2([0-9]{{4}}|[0-9]{{2}}){_HORA}")
_ISO = re.compile(rf"([0-9]{{4}})-([0-9]{{2}})-([0-9]{{2}}){_HORA}")
_LARGO_MAXIMO = 30  # antes de la expresión regular: un texto enorme no se analiza

# Un ticket de mañana es posible (otra zona horaria); uno de hace más de un año, una mala lectura.
_MARGEN_FUTURO = timedelta(days=1)
_ANTIGUEDAD_MAXIMA = timedelta(days=365)


def interpretar_fecha(texto: str | None, hoy: date) -> date | None:
    if texto is None or len(texto) > _LARGO_MAXIMO:
        return None
    limpio = texto.strip()
    fecha = _como_fecha(limpio)
    if fecha is None or not hoy - _ANTIGUEDAD_MAXIMA <= fecha <= hoy + _MARGEN_FUTURO:
        return None
    return fecha


def _como_fecha(texto: str) -> date | None:
    if iso := _ISO.fullmatch(texto):
        ano, mes, dia = (int(parte) for parte in iso.groups())
    elif dma := _DIA_MES_ANO.fullmatch(texto):
        dia, mes = int(dma.group(1)), int(dma.group(3))
        ano = int(dma.group(4))
        if len(dma.group(4)) == 2:
            ano += 2000
    else:
        return None
    try:
        return date(ano, mes, dia)
    except ValueError:  # 31/02, mes 13...
        return None
