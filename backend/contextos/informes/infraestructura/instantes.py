"""Formato de los instantes en los ítems (docs/modelo-datos.md): ISO 8601 en UTC con `Z`."""

from datetime import UTC, datetime

_FORMATO = "%Y-%m-%dT%H:%M:%SZ"


def a_texto(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime(_FORMATO)


def desde_texto(texto: object) -> datetime:
    if not isinstance(texto, str):
        raise ValueError("Instante que no es un texto.")
    return datetime.strptime(texto, _FORMATO).replace(tzinfo=UTC)
