"""Errores del dominio de importacion. Los mensajes nunca llevan valores de las filas
(fechas, conceptos, importes): son datos de una persona y podrían acabar en un log."""


class ArchivoRechazado(ValueError):
    """El archivo entero no se puede importar (codificación, cabeceras, vacío, demasiadas filas).
    El mensaje es para la persona: se guarda como `motivoRechazo` del informe."""


class ImportacionYaExiste(Exception):
    """Ya hay una importación con ese id (409 `conflicto`)."""


class LimiteDeImportaciones(Exception):
    """La persona ya ha hecho hoy todas las importaciones permitidas (409 `limite-alcanzado`)."""


class ImportacionNoEncontrada(LookupError):
    """No hay una importación con ese id para esa persona (404)."""


class HuellaInvalida(ValueError):
    """Los datos de una huella no cumplen las reglas. Sin valores en el mensaje."""
