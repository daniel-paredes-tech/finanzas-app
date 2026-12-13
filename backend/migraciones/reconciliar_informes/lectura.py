"""Lee de `finanzas-datos` lo que hay en informes y en transacciones, ya traducido.

Orden obligatorio: **primero informes y después transacciones** (ver `reconciliar.py`).
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from compartido.eventos import TipoDeCambio
from compartido.mes import Mes
from contextos.informes.aplicacion.cambio_de_transaccion import Registrada
from contextos.informes.entrada.eventos_de_transaccion import leer_cambio
from contextos.informes.infraestructura import item_copia, item_indice_etiqueta
from contextos.transacciones.publicacion.traductor import traducir
from migraciones.reconciliar_informes.diferencias import CopiaViva, EntradaViva, TransaccionViva

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table


class ItemIlegible(Exception):
    """Un ítem que no se puede leer. Solo el tipo de error: ningún dato del ítem ni el `sub`."""


@dataclass(frozen=True, slots=True)
class Informes:
    copias: list[CopiaViva]
    entradas: list[EntradaViva]
    meses_con_resumen: list[tuple[str, Mes]]


def leer_informes(tabla: Table) -> Informes:
    """Las copias `INFTX#` y las entradas `TAG#` **vivas** (sin lápidas) y los meses con resumen
    `SUMMARY#`, de todas las personas."""
    leidos = Informes([], [], [])
    filtro = "begins_with(SK, :copia) OR begins_with(SK, :etiqueta) OR begins_with(SK, :resumen)"
    valores = {":copia": "INFTX#", ":etiqueta": "TAG#", ":resumen": "SUMMARY#"}
    copias, entradas = leidos.copias, leidos.entradas
    for item in _escanear(tabla, filtro, valores):
        usuario = _usuario(item)
        sk = str(item.get("SK", ""))
        try:
            if sk.startswith("SUMMARY#"):
                leidos.meses_con_resumen.append(
                    (usuario, Mes.desde_texto(sk.removeprefix("SUMMARY#")))
                )
            elif sk.startswith("INFTX#"):
                if (movimiento := item_copia.desde_item(item)) is not None:
                    copias.append(CopiaViva(usuario, movimiento))
            elif (entrada := item_indice_etiqueta.desde_item(item)) is not None:
                entradas.append(EntradaViva(usuario, entrada))
        except Exception as error:
            raise ItemIlegible(
                f"Ítem de informes que no se puede leer ({type(error).__name__})."
            ) from None
    return leidos


def leer_transacciones(tabla: Table) -> list[TransaccionViva]:
    """Cada `TX#` como lo vería informes en un `TransaccionRegistrada`: el mismo traductor
    (con sus upcasters) y la misma validación que en el camino real, como la migración 0002."""
    filtro = "tipoEntidad = :tipo AND begins_with(SK, :prefijo)"
    valores = {":tipo": "Transaccion", ":prefijo": "TX#"}
    return [_como_evento(item) for item in _escanear(tabla, filtro, valores)]


def _como_evento(item: dict[str, Any]) -> TransaccionViva:
    try:
        traducido = traducir(TipoDeCambio.INSERT, item, None)
        usuario, cambio = leer_cambio(
            {
                "source": traducido.fuente,
                "detail-type": traducido.nombre,
                "detail": {
                    "version": traducido.version,
                    "usuarioId": traducido.usuario_id,
                    **traducido.datos,
                },
            }
        )
    except Exception as error:
        raise ItemIlegible(f"Transacción que no se puede leer ({type(error).__name__}).") from None
    if not isinstance(cambio, Registrada):
        raise ItemIlegible("El traductor no dio un alta.")
    return TransaccionViva(usuario, cambio)


def _usuario(item: dict[str, Any]) -> str:
    pk = str(item.get("PK", ""))
    if not pk.startswith("USER#"):
        raise ItemIlegible("Ítem de informes fuera de una persona.")
    return pk.removeprefix("USER#")


def _escanear(tabla: Table, filtro: str, valores: dict[str, str]) -> Iterator[dict[str, Any]]:
    """Un `Scan` con lectura consistente, página a página: la tabla es pequeña y esto se
    ejecuta pocas veces y a mano."""
    argumentos: dict[str, Any] = {
        "FilterExpression": filtro,
        "ExpressionAttributeValues": valores,
        "ConsistentRead": True,
    }
    while True:
        respuesta = tabla.scan(**argumentos)
        yield from respuesta.get("Items", [])
        siguiente = respuesta.get("LastEvaluatedKey")
        if not siguiente:
            return
        argumentos["ExclusiveStartKey"] = siguiente
