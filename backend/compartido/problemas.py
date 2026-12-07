"""Cuerpos de error RFC 9457 (`application/problem+json`), comunes a todas las APIs.

Diccionarios puros, sin Powertools: cada handler los envuelve en su respuesta. `type` es una
URN (`urn:finanzas:problema:<codigo>`), que identifica el problema sin inventar un dominio.
La lista de tipos se repite en `contratos/api/openapi.yaml` (esquema `Problema`).
"""

from dataclasses import dataclass
from enum import Enum
from typing import Any

CONTENT_TYPE = "application/problem+json"


class TipoDeProblema(Enum):
    # (código de la URN, estado HTTP, título fijo)
    VALIDACION = ("validacion", 400, "La petición no es válida")
    NO_AUTENTICADO = ("no-autenticado", 401, "Falta la identidad o no es válida")
    NO_ENCONTRADA = ("no-encontrada", 404, "No existe")
    CONFLICTO = ("conflicto", 409, "Ya existe")
    PETICION_EN_CURSO = ("peticion-en-curso", 409, "Hay otra petición en curso con esta clave")
    VERSION_DISTINTA = ("version-distinta", 412, "La versión no es la actual")
    CLAVE_DE_IDEMPOTENCIA_REUTILIZADA = (
        "clave-de-idempotencia-reutilizada",
        422,
        "La Idempotency-Key ya se usó con otro cuerpo",
    )
    FALTA_IF_MATCH = ("falta-if-match", 428, "Falta la cabecera If-Match")
    LIMITE_ALCANZADO = ("limite-alcanzado", 409, "Se ha alcanzado el límite")
    CUPO_AGOTADO = ("cupo-agotado", 429, "Se ha agotado el cupo diario")  # ADR 0019
    ERROR_INTERNO = ("error-interno", 500, "Error interno")

    def __init__(self, codigo: str, status: int, titulo: str) -> None:
        self.urn = f"urn:finanzas:problema:{codigo}"
        self.status = status
        self.titulo = titulo


@dataclass(frozen=True, slots=True)
class Problema:
    tipo: TipoDeProblema
    detalle: str | None = None
    errores: tuple[tuple[str, str], ...] = ()  # (campo, mensaje)

    def cuerpo(self) -> dict[str, Any]:
        cuerpo: dict[str, Any] = {
            "type": self.tipo.urn,
            "title": self.tipo.titulo,
            "status": self.tipo.status,
        }
        if self.detalle is not None:
            cuerpo["detail"] = self.detalle
        if self.errores:
            cuerpo["errores"] = [
                {"campo": campo, "mensaje": mensaje} for campo, mensaje in self.errores
            ]
        return cuerpo
