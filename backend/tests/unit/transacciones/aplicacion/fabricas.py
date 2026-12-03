"""Datos de prueba comunes a los tests de los casos de uso."""

from datetime import UTC, datetime, timedelta

from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion

USUARIO = "0d9e8f7a-6b5c-4d3e-8f2a-1b0c9d8e7f6a"
OTRO_USUARIO = "a1b2c3d4-e5f6-4a7b-8c9d-0e1f2a3b4c5d"
ID = "6f1c2d3e-4b5a-4c6d-8e7f-0a1b2c3d4e5f"
OTRO_ID = "7a2b3c4d-5e6f-4a7b-9c8d-1e2f3a4b5c6d"
INICIO = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)


class RelojFalso:
    """Avanza un minuto en cada llamada: así se ve qué instante usó cada operación."""

    def __init__(self, inicio: datetime = INICIO) -> None:
        self.actual = inicio - timedelta(minutes=1)

    def __call__(self) -> datetime:
        self.actual += timedelta(minutes=1)
        return self.actual


def datos(**cambios: object) -> DatosTransaccion:
    valores: dict[str, object] = {
        "fecha": "2026-12-03",
        "tipo": "GASTO",
        "importe_centimos": 1250,
        "categoria": "RESTAURANTES",
        "metodo_pago": "TARJETA",
        "naturaleza_gasto": "VARIABLE",
        "etiquetas": ["viaje"],
        "nota": None,
    }
    return DatosTransaccion.desde_valores(**(valores | cambios))
