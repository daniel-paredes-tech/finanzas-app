"""Las etiquetas se normalizan igual en plantillas, recurrentes y transacciones (ADR 0012 y 0023).

Plantillas y recurrentes tienen su propia copia de la normalización (los contextos no se
importan). Como guardan las etiquetas que luego llevará la transacción, las tres copias deben
dar el mismo resultado, y rechazar lo mismo, para cualquier entrada.
"""

import pytest

from contextos.plantillas.dominio import etiquetas as de_plantillas
from contextos.recurrentes.dominio import etiquetas as de_recurrentes
from contextos.transacciones.dominio import etiquetas as de_transacciones

ENTRADAS: list[object] = [
    "viaje",
    "#Viaje Lisboa",
    "  # viaje  ",
    "Café",  # tilde combinada (macOS): NFC
    "niño-ñandú",
    "a" * 30,
    "a" * 31,
    "x" * 41,
    # 40 y 41 caracteres de entrada que, sin los espacios, caben: solo la regla de los 40
    # caracteres de entrada los distingue (una prueba de mutación lo echó en falta).
    " " * 35 + "viaje",
    " " * 36 + "viaje",
    "viaje-",
    "-viaje",
    "-",
    "",
    "#",
    "##viaje",
    "mal_formada",
    "dos  espacios",
    "TAB\tDENTRO",
    7,
    None,
]


def resultado(modulo: object, entrada: object) -> str:
    try:
        return modulo.normalizar_etiqueta(entrada)  # type: ignore[attr-defined, no-any-return]
    except ValueError:
        return "<inválida>"


@pytest.mark.parametrize("entrada", ENTRADAS)
def test_misma_normalizacion(entrada: object) -> None:
    assert resultado(de_plantillas, entrada) == resultado(de_transacciones, entrada)
    assert resultado(de_recurrentes, entrada) == resultado(de_transacciones, entrada)


def test_mismas_reglas_de_lista() -> None:
    assert de_plantillas.MAX_ETIQUETAS == de_transacciones.MAX_ETIQUETAS
    assert de_recurrentes.MAX_ETIQUETAS == de_transacciones.MAX_ETIQUETAS
    lista = ["#Viaje", "viaje", "Lisboa"]
    assert de_plantillas.normalizar_etiquetas(lista) == de_transacciones.normalizar_etiquetas(lista)
    assert de_recurrentes.normalizar_etiquetas(lista) == de_transacciones.normalizar_etiquetas(
        lista
    )
