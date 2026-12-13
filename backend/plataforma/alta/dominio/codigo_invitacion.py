"""El código de invitación: uno solo, el mismo para todas las personas (ADR 0030).

Solo se guarda su **hash** (SHA-256 en hexadecimal), en SSM. El código tiene unos 79 bits de azar
(`scripts/codigo-invitacion.sh`), así que no hace falta sal ni un hash lento: adivinarlo por
fuerza bruta es imposible en la práctica, y el hash no deja leerlo.

Se compara sin distinguir mayúsculas ni espacios a los lados (se escribe a mano, a menudo en
el móvil) y en tiempo constante (`hmac.compare_digest`).
"""

from __future__ import annotations

import hashlib
import hmac
import re
from typing import TypeGuard

MAX_LONGITUD = 64
_HASH = re.compile(r"[0-9a-f]{64}")


def normalizar(codigo: str) -> str:
    return codigo.strip().lower()


def hash_de(codigo: str) -> str:
    return hashlib.sha256(normalizar(codigo).encode("utf-8")).hexdigest()


def es_hash(texto: object) -> TypeGuard[str]:
    return isinstance(texto, str) and _HASH.fullmatch(texto) is not None


def coincide(codigo: object, hash_guardado: str) -> bool:
    """`False` también si no es un texto o es enorme: no se calcula nada con lo que no vale."""
    if not isinstance(codigo, str) or not codigo.strip() or len(codigo) > MAX_LONGITUD:
        return False
    return hmac.compare_digest(hash_de(codigo), hash_guardado)
