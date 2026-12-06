"""Datos de prueba comunes a los tests de plantillas."""

from datetime import UTC, datetime, timedelta

from contextos.plantillas.dominio.datos_plantilla import DatosPlantilla

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ID = "0a1b2c3d-4e5f-4a6b-9c7d-8e9f0a1b2c3d"
OTRO_ID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
INICIO = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)


class RelojFalso:
    """Avanza un minuto en cada llamada: así se ve qué instante usó cada operación."""

    def __init__(self, inicio: datetime = INICIO) -> None:
        self.actual = inicio - timedelta(minutes=1)

    def __call__(self) -> datetime:
        self.actual += timedelta(minutes=1)
        return self.actual


def id_numero(n: int) -> str:
    """Un UUID v4 distinto para cada n (para crear muchas plantillas)."""
    return f"{n:08x}-0000-4000-8000-000000000000"


def datos(**cambios: object) -> DatosPlantilla:
    valores: dict[str, object] = {
        "nombre": "Café",
        "tipo": "GASTO",
        "importe_centimos": 150,
        "categoria": "RESTAURANTES",
        "metodo_pago": "TARJETA",
        "naturaleza_gasto": "VARIABLE",
        "etiquetas": ["desayuno"],
        "orden": 0,
    }
    return DatosPlantilla.desde_valores(**(valores | cambios))
