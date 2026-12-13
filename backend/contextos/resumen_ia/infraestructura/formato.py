"""Formato español de importes, porcentajes y meses, para el email y para la IA.

Presentación de los canales: vive en infraestructura/, no en el dominio.
"""

from collections.abc import Callable

from compartido.mes import Mes

_MESES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)


def euros(centimos: int) -> str:
    """123456 → "1.234,56 €" (punto de miles y coma decimal)."""
    return _con_dos_decimales(centimos) + " €"


def porcentaje(puntos_basicos: int) -> str:
    """2500 → "25,00 %" (10000 puntos básicos = 100 %)."""
    return _con_dos_decimales(puntos_basicos) + " %"


def con_signo(formatear: Callable[[int], str], valor: int) -> str:
    """Con "+" delante si es positivo: "+300,00 €". El cero, sin signo."""
    texto = formatear(valor)
    return f"+{texto}" if valor > 0 else texto


def mes_en_texto(mes: Mes) -> str:
    return f"{_MESES[mes.numero - 1]} de {mes.anio}"


def _con_dos_decimales(centesimas: int) -> str:
    signo = "-" if centesimas < 0 else ""
    enteros, resto = divmod(abs(centesimas), 100)
    return f"{signo}{enteros:,}".replace(",", ".") + f",{resto:02d}"
