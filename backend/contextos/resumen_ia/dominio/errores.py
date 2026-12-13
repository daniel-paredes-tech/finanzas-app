"""Errores del dominio de resumen-ia. Sus mensajes nunca llevan valores (importes, textos)."""


class CifrasNoValidas(ValueError):
    """Las cifras de un mes no son coherentes (negativos, tipos que no son enteros...)."""


class MesAnteriorIncorrecto(ValueError):
    """Se ha pedido comparar con un mes que no es el anterior."""


class ComentarioNoValido(ValueError):
    """El texto de la IA no se puede poner en un email."""
