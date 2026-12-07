"""Errores del dominio de importacion. Los mensajes nunca llevan valores de las filas
(fechas, conceptos, importes): son datos de una persona y podrían acabar en un log."""


class ArchivoRechazado(ValueError):
    """El archivo entero no se puede importar (codificación, cabeceras, vacío, demasiadas filas).
    El mensaje es para la persona: se guarda como `motivoRechazo` del informe."""
