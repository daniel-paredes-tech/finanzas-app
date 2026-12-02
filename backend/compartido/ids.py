"""Generación y validación de IDs. Solo piezas técnicas: el formato de cada ID de negocio
(p. ej. `REC-<idRecurrente>-<YYYY-MM>`) lo define el contexto dueño.
"""

import hashlib
import json
import re
import uuid

# Forma canónica: minúsculas, con guiones, versión 4 y variante RFC 9562 (8, 9, a o b).
_UUID_V4 = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}")


def nuevo_id() -> str:
    """UUID v4 aleatorio en forma canónica."""
    return str(uuid.uuid4())


def es_uuid_v4(texto: str) -> bool:
    """True si el texto es un UUID v4 en forma canónica (minúsculas y con guiones).

    Es estricta a propósito: el ID acaba en una clave de DynamoDB, donde "ABC" y "abc"
    son claves distintas. fullmatch (y no `$`) para no aceptar un salto de línea al final.
    """
    return _UUID_V4.fullmatch(texto) is not None


def id_por_hash(*partes: str) -> str:
    """ID determinista: el mismo para las mismas partes, en el mismo orden.

    Las partes se codifican como una lista JSON antes del SHA-256, y no con "|".join():
    así ("a|b", "c") y ("a", "b|c") no colisionan. Normalizar las partes (espacios,
    mayúsculas, Unicode) es cosa de quien llama, porque depende de su negocio.

    No cambies la codificación: todos los IDs que dependen de ella cambiarían. Lo vigila
    test_valor_de_referencia_fijo.
    """
    if not partes:
        raise ValueError("id_por_hash necesita al menos una parte.")
    texto = json.dumps(list(partes), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()
