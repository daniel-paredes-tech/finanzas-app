"""Errores del dominio de informes. Los mensajes nunca llevan importes ni categorías."""


class MovimientoInvalido(ValueError):
    """Los datos de un movimiento no cumplen las reglas (ver `movimiento.py`)."""
