"""Datos de prueba comunes a los tests de recurrentes."""

from datetime import UTC, datetime, timedelta

from contextos.recurrentes.dominio.datos_recurrente import DatosRecurrente

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ID = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
OTRO_ID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
INICIO = datetime(2026, 12, 9, 10, 0, tzinfo=UTC)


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


def datos(**cambios: object) -> DatosRecurrente:
    valores: dict[str, object] = {
        "nombre": "Alquiler",
        "tipo": "GASTO",
        "importe_centimos": 80000,
        "categoria": "VIVIENDA",
        "metodo_pago": "TRANSFERENCIA",
        "naturaleza_gasto": "FIJO",
        "dia_del_mes": 1,
        "activo": True,
    }
    return DatosRecurrente.desde_valores(**(valores | cambios))
