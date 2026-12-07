"""Traduce los registros de DynamoDB Streams (formato de AWS) en `CambioDeItem`."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from boto3.dynamodb.types import TypeDeserializer

from compartido.eventos import TipoDeCambio
from plataforma.publicador.aplicacion.cambio_de_item import CambioDeItem

_deserializador = TypeDeserializer()


class RegistroIlegible(ValueError):
    """Un registro sin los campos que DynamoDB Streams siempre pone. Su `posicion` (si se pudo
    leer) es desde dónde reintentar."""

    def __init__(self, posicion: str | None) -> None:
        super().__init__("Registro del stream ilegible.")
        self.posicion = posicion


def a_cambios_hasta_el_primer_ilegible(
    registros: Sequence[Mapping[str, Any]],
) -> tuple[list[CambioDeItem], RegistroIlegible | None]:
    """Los cambios legibles antes del primer registro ilegible, y ese error (o `None`)."""
    cambios: list[CambioDeItem] = []
    for registro in registros:
        try:
            cambios.append(_a_cambio(registro))
        except RegistroIlegible as error:
            return cambios, error
    return cambios, None


def _a_cambio(registro: Mapping[str, Any]) -> CambioDeItem:
    dynamodb = registro.get("dynamodb")
    if not isinstance(dynamodb, Mapping):
        raise RegistroIlegible(None)
    posicion = dynamodb.get("SequenceNumber")
    if not isinstance(posicion, str):
        raise RegistroIlegible(None)
    try:
        segundos = dynamodb["ApproximateCreationDateTime"]
        return CambioDeItem(
            id_registro=str(registro["eventID"]),
            posicion=posicion,
            tipo=TipoDeCambio(registro["eventName"]),
            nueva=_imagen(dynamodb.get("NewImage")),
            vieja=_imagen(dynamodb.get("OldImage")),
            aproximado_en=datetime.fromtimestamp(float(segundos), UTC).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            ),
        )
    except (KeyError, TypeError, ValueError, OverflowError):
        raise RegistroIlegible(posicion) from None


def _imagen(imagen: object) -> dict[str, Any] | None:
    if imagen is None:
        return None
    if not isinstance(imagen, Mapping):
        raise TypeError("Imagen con un formato inesperado.")
    return {clave: _deserializador.deserialize(valor) for clave, valor in imagen.items()}
