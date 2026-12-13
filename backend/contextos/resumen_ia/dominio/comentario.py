"""Comentario: el texto de la IA, revalidado antes de llegar a un email (ADR 0026, D4).

El modelo puede no respetar las instrucciones, así que aquí se exige lo que el email necesita:
texto plano, corto, sin enlaces, sin direcciones y sin HTML. Un email con un enlace escrito por
una IA se parecería demasiado a un *phishing*. Los errores nunca copian el texto.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from compartido.texto import tiene_caracteres_prohibidos
from contextos.resumen_ia.dominio.errores import ComentarioNoValido

MAX_CARACTERES = 1200
# Enlaces (con o sin esquema), direcciones de email y etiquetas o entidades HTML.
_PROHIBIDO = re.compile(r"https?:|www\.|@|<|>", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Comentario:
    texto: str

    @classmethod
    def desde_texto(cls, texto: object) -> Comentario:
        if not isinstance(texto, str):
            raise ComentarioNoValido("El comentario no es texto.")
        limpio = texto.replace("\r\n", "\n").strip()
        if not limpio:
            raise ComentarioNoValido("El comentario está vacío.")
        if len(limpio) > MAX_CARACTERES:
            raise ComentarioNoValido("El comentario es demasiado largo.")
        if tiene_caracteres_prohibidos(limpio, multilinea=True) or "\t" in limpio:
            raise ComentarioNoValido("El comentario tiene caracteres de control.")
        if _PROHIBIDO.search(limpio):
            raise ComentarioNoValido("El comentario tiene enlaces, direcciones o HTML.")
        return cls(limpio)
