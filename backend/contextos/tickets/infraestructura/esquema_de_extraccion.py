"""Copia del esquema de la extracción con IA (contratos/ia/extraccion-ticket.v1.json, ADR 0025).

Copia a propósito: el zip de la Lambda solo lleva código de backend/ (ADR 0010). Un test de
contrato comprueba que es idéntica al archivo del contrato; si se cambia uno, falla.
"""

# Las descripciones son el texto exacto del contrato: no se parten para no desviarse de él.
# ruff: noqa: E501

from typing import Any

ESQUEMA: dict[str, Any] = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "https://finanzas-app/contratos/ia/extraccion-ticket.v1.json",
    "title": "Extracción de un ticket con IA, v1 (ADR 0025)",
    "description": "Lo que debe devolver el modelo al leer la foto de un ticket. El adaptador Bedrock lo envía como esquema de la herramienta forzada y vuelve a validar la respuesta contra él: el modelo puede no respetarlo. La IA extrae y el código interpreta: fecha e importe se piden tal como están impresos y los convierte el dominio (en la prueba del 10/12/2026 el modelo leyó 05/12/2026 como 12 de mayo y devolvió el importe con coma). Solo palabras clave que entiende Bedrock (type, properties, required, enum, description).",
    "type": "object",
    "additionalProperties": False,
    "required": ["legible"],
    "properties": {
        "legible": {
            "type": "boolean",
            "description": "false si la imagen no es un ticket de compra o no se puede leer. Entonces no se rellena nada más.",
        },
        "fechaImpresa": {
            "type": "string",
            "description": "La fecha de compra copiada EXACTAMENTE como aparece impresa, carácter a carácter, sin convertirla ni reordenarla (p. ej. 05/12/2026). Omitir si no se lee con seguridad.",
        },
        "totalImpreso": {
            "type": "string",
            "description": "El importe TOTAL pagado copiado EXACTAMENTE como aparece impreso, sin símbolo de moneda y sin cambiar comas ni puntos (p. ej. 15,79). Omitir si no se lee con seguridad.",
        },
        "comercio": {
            "type": "string",
            "description": "Nombre comercial de la tienda, sin dirección ni NIF. Omitir si no se lee.",
        },
        "categoria": {
            "type": "string",
            "description": "La categoría de gasto que mejor encaja con lo comprado.",
            "enum": [
                "VIVIENDA",
                "SUMINISTROS",
                "ALIMENTACION",
                "RESTAURANTES",
                "TRANSPORTE",
                "SALUD",
                "OCIO",
                "ROPA",
                "SUSCRIPCIONES",
                "EDUCACION",
                "REGALOS",
                "OTROS_GASTOS",
            ],
        },
        "metodoPago": {
            "type": "string",
            "description": "TARJETA si el ticket indica pago con tarjeta, EFECTIVO si indica efectivo. Omitir si no lo dice.",
            "enum": ["EFECTIVO", "TARJETA"],
        },
    },
}
