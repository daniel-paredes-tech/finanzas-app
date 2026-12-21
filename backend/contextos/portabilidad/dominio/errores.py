"""Errores del dominio de portabilidad. Ningún mensaje lleva valores de la persona (plan 9.3)."""

from __future__ import annotations


class TransicionNoValida(Exception):
    """El cambio de estado no se permite desde el estado actual."""


class ExportacionYaExiste(Exception):
    """Ya hay una exportación con ese id (409)."""


class ExportacionNoEncontrada(Exception):
    """No existe esa exportación de esta persona (404)."""


class ImportacionYaExiste(Exception):
    """Ya hay una importación con ese id (409)."""


class ImportacionNoEncontrada(Exception):
    """No existe esa importación de esta persona (404)."""


class ImportacionNoConfirmable(Exception):
    """No está en BORRADOR, o han pasado las 12 horas para confirmarla (409)."""


class CupoAgotado(Exception):
    """La persona ya ha hecho hoy las exportaciones o importaciones del día (D6, 429)."""

    def __init__(self, reintentar_en_segundos: int = 1) -> None:
        super().__init__("Cupo diario de portabilidad agotado.")
        self.reintentar_en_segundos = reintentar_en_segundos


class ArchivoNoValido(Exception):
    """El archivo subido no se puede importar. `motivo` es un texto fijo, sin datos."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


class ParteNoValida(Exception):
    """La parte de un contexto falta o no cumple su contrato. Solo dice de qué contexto."""

    def __init__(self, contexto: str) -> None:
        super().__init__(f"La parte de {contexto} no es válida.")
        self.contexto = contexto
