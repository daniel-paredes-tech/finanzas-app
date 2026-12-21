"""Por qué no se carga un elemento del archivo (D10; ADR 0036, "Catálogo de motivos").

Códigos fijos: nunca llevan datos de la persona. Los tres que también usan los contextos tienen el
mismo texto que `compartido/partes_portables.py` (un test lo comprueba); no se importan de allí
para no atar el dominio a una pieza técnica.
"""

from __future__ import annotations

DATOS_NO_VALIDOS = "datos-no-validos"
REPETIDO = "repetido"
MES_POSTERIOR = "mes-posterior"
LIMITE_ALCANZADO = "limite-alcanzado"
PARTE_NO_ENCONTRADA = "parte-no-encontrada"

MOTIVOS = frozenset(
    {DATOS_NO_VALIDOS, REPETIDO, MES_POSTERIOR, LIMITE_ALCANZADO, PARTE_NO_ENCONTRADA}
)
