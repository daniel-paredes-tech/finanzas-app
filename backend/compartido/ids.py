"""Generación y validación de IDs. Solo piezas técnicas: el formato de cada ID de negocio
(p. ej. `REC-<idRecurrente>-<YYYY-MM>`) lo define el contexto dueño.
"""

import hashlib
import json
import re
import uuid
from typing import TypeGuard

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


# El `sub` de Cognito: UUID en forma canónica (minúsculas y con guiones), sin exigir versión ni
# variante: Cognito no promete un v4 (el de prueba-a empieza por 7d907754-d0c1-70df).
SUB = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_SUB = re.compile(SUB)


def es_sub(texto: object) -> TypeGuard[str]:
    """True si es un `sub` de Cognito. Los lectores de eventos y de claves de S3 lo exigen antes
    de construir `USER#<sub>` o `<sub>/` (mantenimiento 01; revisión de seguridad de las etapas 6,
    R3, y 8, R4): un valor raro no llega a la tabla ni a un prefijo de S3."""
    return isinstance(texto, str) and _SUB.fullmatch(texto) is not None
