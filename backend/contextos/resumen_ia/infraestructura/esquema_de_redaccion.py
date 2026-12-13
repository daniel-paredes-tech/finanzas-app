"""Copia del esquema de la redacción con IA (contratos/ia/redaccion-resumen.v1.json, ADR 0026).

Copia a propósito: el zip de la Lambda solo lleva código de backend/ (ADR 0010). Un test de
contrato comprueba que es idéntica al archivo del contrato; si se cambia uno, falla.
"""

# Las descripciones son el texto exacto del contrato: no se parten para no desviarse de él.
# ruff: noqa: E501

from typing import Any

ESQUEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://finanzas-app/contratos/ia/redaccion-resumen.v1.json",
    "title": "Redacción del resumen mensual con IA, v1 (ADR 0026)",
    "description": "Lo que debe devolver el modelo al comentar el mes de una persona. El adaptador Bedrock lo envía como esquema de la herramienta forzada y vuelve a validar la respuesta: el modelo puede no respetarlo. La IA solo comenta: las cifras del email las pone el código a partir de los agregados, así que una cifra inventada nunca llega a la persona. Solo palabras clave que entiende Bedrock (type, properties, required, description).",
    "type": "object",
    "additionalProperties": False,
    "required": ["comentario"],
    "properties": {
        "comentario": {
            "type": "string",
            "description": "Dos o tres frases en español, tuteando, sobre lo más llamativo del mes y, como mucho, un consejo práctico y prudente. Sin enlaces, sin direcciones de email, sin HTML y sin inventar datos que no estén en las cifras. Como máximo 1.000 caracteres.",
        }
    },
}
