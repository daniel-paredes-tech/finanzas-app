"""`Cache-Control: no-store` en las respuestas de la API (mantenimiento 01; revisión de la
etapa 5, C3).

Las respuestas llevan datos financieros de la persona: ni el navegador ni ninguna caché
intermedia deben guardarlas. Se aplica a la respuesta **final** de cada handler (la que devuelve
`resolve`), así que cubre también los errores, las respuestas repetidas por idempotencia y el
429 del cupo. Un test de `test_reglas_de_capas.py` exige que todas las APIs lo usen.

No depende de Powertools: recibe y devuelve el diccionario de la respuesta HTTP API (v2).
"""

from typing import Any

CABECERA = "Cache-Control"
VALOR = "no-store"


def sin_cache(respuesta: dict[str, Any]) -> dict[str, Any]:
    cabeceras = {
        nombre: valor
        for nombre, valor in (respuesta.get("headers") or {}).items()
        if nombre.lower() != CABECERA.lower()
    }
    cabeceras[CABECERA] = VALOR
    return {**respuesta, "headers": cabeceras}
