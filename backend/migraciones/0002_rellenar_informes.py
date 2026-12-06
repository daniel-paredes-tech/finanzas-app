"""0002: rellena informes con las transacciones anteriores a la etapa 5 (ADR 0017, decisión 6).

Los movimientos registrados antes de desplegar los proyectores no tienen copia (`INFTX#`),
ni entradas en el índice de etiquetas (`TAG#`), ni resumen (`SUMMARY#`). Esta migración los
crea con el **mismo código** que usan los proyectores:
- cada `TX#` se lee con el traductor público de transacciones (sus upcasters, ADR 0015), como
  haría el publicador, y se valida como lo valida informes en el borde;
- después se escribe su copia y sus etiquetas (escrituras condicionales por `versionTx`) y se
  recalcula **una vez** cada mes afectado (bloqueo optimista).

Es idempotente por construcción: repetirla no cambia nada (las copias y las etiquetas ya están
en su versión, y el recálculo da lo mismo y no escribe). También sirve para **recuperar**
informes si se pierden eventos (ADR 0015: la cola de fallidos de Streams solo guarda
metadatos): ejecutar de nuevo `subir()`, aunque ya esté registrada, es seguro.

No reescribe ningún ítem existente que no sea de informes: solo lee `TX#`. Se ejecuta **después**
de desplegar los proyectores, para que lo que cambie mientras tanto llegue por los eventos (las
escrituras condicionales hacen que el orden no importe).

Excepción aceptada a "solo el dueño escribe" (ADR 0001 y 0006): escribe ítems de informes con
el código de informes. Sus errores solo llevan el tipo, nunca ítems, importes ni `sub`.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

import boto3

from compartido.eventos import TipoDeCambio
from compartido.mes import Mes
from contextos.informes.aplicacion.actualizar_indice_de_etiquetas import (
    ActualizarIndiceDeEtiquetas,
)
from contextos.informes.aplicacion.cambio_de_transaccion import Registrada
from contextos.informes.aplicacion.recalcular_resumen_del_mes import RecalcularResumenDelMes
from contextos.informes.entrada.eventos_de_transaccion import leer_cambio
from contextos.informes.infraestructura.reloj_sistema import ahora_utc
from contextos.informes.infraestructura.repositorio_copias_dynamodb import (
    RepositorioDeCopiasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_indice_etiquetas_dynamodb import (
    RepositorioDeIndiceDeEtiquetasDynamoDB,
)
from contextos.informes.infraestructura.repositorio_resumenes_dynamodb import (
    RepositorioDeResumenesDynamoDB,
)
from contextos.transacciones.publicacion.traductor import traducir

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.service_resource import Table

DESCRIPCION = "Rellena informes (copias, etiquetas y resúmenes) con las transacciones existentes"


class TransaccionIlegible(Exception):
    """Un `TX#` que no se puede traducir. Solo el tipo de error: ningún dato del ítem."""


def subir(tabla: Table) -> None:
    # Un cliente de bajo nivel propio, y no `tabla.meta.client`: el de un recurso lleva enganchada
    # la conversión de tipos de Python a DynamoDB y volvería a convertir los `{"S": ...}` que ya
    # envían los repositorios ("Type mismatch ... expected: S actual: M"). Misma región, y la
    # misma identidad: el perfil que fija scripts/migrar.sh.
    cliente = boto3.client("dynamodb", region_name=tabla.meta.client.meta.region_name)
    copias = RepositorioDeCopiasDynamoDB(cliente, tabla.name)
    etiquetas = ActualizarIndiceDeEtiquetas(
        RepositorioDeIndiceDeEtiquetasDynamoDB(cliente, tabla.name), ahora_utc
    )
    recalcular = RecalcularResumenDelMes(
        RepositorioDeResumenesDynamoDB(cliente, tabla.name), copias, ahora_utc
    )

    meses: set[tuple[str, Mes]] = set()
    for item in _transacciones(tabla):
        usuario, cambio = _como_evento(item)
        movimiento = cambio.transaccion.movimiento
        copias.guardar(usuario, movimiento, ahora_utc())
        etiquetas.ejecutar(usuario, cambio)
        meses.add((usuario, movimiento.mes))

    # Una vez por mes, al final: recalcular tras cada movimiento releería el mes entero n veces.
    for usuario, mes in sorted(meses, key=lambda par: (par[0], par[1])):
        recalcular.ejecutar(usuario, mes)


def _transacciones(tabla: Table) -> Iterator[dict[str, Any]]:
    """Todos los ítems `TX#`, página a página. Un `Scan` (no hay índice por tipo): esta tabla es
    pequeña y la migración se ejecuta pocas veces y a mano."""
    argumentos: dict[str, Any] = {
        "FilterExpression": "tipoEntidad = :tipo AND begins_with(SK, :prefijo)",
        "ExpressionAttributeValues": {":tipo": "Transaccion", ":prefijo": "TX#"},
        # Lectura consistente: lo que se acaba de escribir también se rellena.
        "ConsistentRead": True,
    }
    while True:
        respuesta = tabla.scan(**argumentos)
        yield from respuesta.get("Items", [])
        siguiente = respuesta.get("LastEvaluatedKey")
        if not siguiente:
            return
        argumentos["ExclusiveStartKey"] = siguiente


def _como_evento(item: dict[str, Any]) -> tuple[str, Registrada]:
    """El ítem como lo vería informes en un `TransaccionRegistrada`: mismo traductor y misma
    validación que en el camino real (publicador → bus → proyector)."""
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
        raise TransaccionIlegible(
            f"Transacción que no se puede rellenar ({type(error).__name__})."
        ) from None
    if not isinstance(cambio, Registrada):
        raise TransaccionIlegible("El traductor no dio un alta.")
    return usuario, cambio
