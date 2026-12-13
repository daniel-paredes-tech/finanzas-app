"""Datos de prueba comunes a los tests de tickets. Todo inventado: ni personas ni tickets reales."""

from datetime import UTC, date, datetime, timedelta

from contextos.tickets.dominio.categoria import CategoriaGasto
from contextos.tickets.dominio.datos_extraidos import DatosExtraidos
from contextos.tickets.dominio.lectura import LecturaDeTicket
from contextos.tickets.dominio.metodo_pago import MetodoPagoDeTicket

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ID = "7d4e3f2a-1b0c-4d9e-8f7a-6b5c4d3e2f1a"
OTRO_ID = "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d"
INICIO = datetime(2026, 12, 10, 9, 0, tzinfo=UTC)
HOY = date(2026, 12, 10)


class RelojFalso:
    """Avanza un minuto en cada llamada: así se ve qué instante usó cada operación."""

    def __init__(self, inicio: datetime = INICIO) -> None:
        self.actual = inicio - timedelta(minutes=1)

    def __call__(self) -> datetime:
        self.actual += timedelta(minutes=1)
        return self.actual


def id_numero(n: int) -> str:
    """Un UUID v4 distinto para cada n."""
    return f"{n:08x}-0000-4000-8000-000000000000"


def lectura(**cambios: object) -> LecturaDeTicket:
    """La lectura del ticket inventado de la prueba del 10/12/2026 (ADR 0025)."""
    campos: dict[str, object] = {
        "legible": True,
        "fecha_impresa": "05/12/2026",
        "total_impreso": "15,79",
        "comercio": "SUPERMERCADO EJEMPLO S.L.",
        "categoria": "ALIMENTACION",
        "metodo_pago": "TARJETA",
    }
    return LecturaDeTicket(**(campos | cambios))  # type: ignore[arg-type]


def datos_leidos(**cambios: object) -> DatosExtraidos:
    campos: dict[str, object] = {
        "fecha": date(2026, 12, 5),
        "importe_centimos": 1579,
        "categoria": CategoriaGasto.ALIMENTACION,
        "metodo_pago": MetodoPagoDeTicket.TARJETA,
        "comercio": "SUPERMERCADO EJEMPLO S.L.",
    }
    return DatosExtraidos(**(campos | cambios))  # type: ignore[arg-type]
