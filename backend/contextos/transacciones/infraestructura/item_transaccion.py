"""Traducción entre la entidad Transaccion y su ítem de `finanzas-datos` (docs/modelo-datos.md).

Sin E/S: trabaja con diccionarios de Python ya deserializados (los números de DynamoDB
llegan como Decimal). El repositorio se encarga de hablar con DynamoDB.

Formato del ítem (schemaVersion 1):
    PK = USER#<usuario>, SK = TX#<YYYY-MM-DD>#<id>
    tipoEntidad, schemaVersion, version, creadoEn, actualizadoEn
    id, fecha, tipo, importeCentimos, moneda, categoria, metodoPago, etiquetas, origen
    naturalezaGasto, nota, origenId y correlationId solo si tienen valor (un atributo
    ausente no ocupa nada)

correlationId (ADR 0015) tampoco sube schemaVersion: es opcional, lo pone el repositorio con el
de la petición que escribe y solo lo lee el publicador de eventos.

origenId (ADR 0005) se añadió sin subir schemaVersion: es opcional, y un ítem anterior sin él
ya significa "sin valor", que es lo correcto para las transacciones MANUAL que había.
"""

from datetime import UTC, date, datetime
from typing import Any

from compartido.dinero import Dinero
from compartido.enteros import a_entero
from compartido.mes import Mes
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.transacciones.dominio.categoria import Categoria
from contextos.transacciones.dominio.datos_transaccion import DatosTransaccion
from contextos.transacciones.dominio.metodo_pago import MetodoPago
from contextos.transacciones.dominio.naturaleza_gasto import NaturalezaGasto
from contextos.transacciones.dominio.origen import Origen
from contextos.transacciones.dominio.tipo import Tipo
from contextos.transacciones.dominio.transaccion import Transaccion

TIPO_ENTIDAD = "Transaccion"
# La versión actual de la forma del ítem y los pasos para llegar a ella (ADR 0006).
# Al cambiar la forma: subir version_actual, añadir el paso y su test.
CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=1, pasos={})

_FORMATO_INSTANTE = "%Y-%m-%dT%H:%M:%SZ"


class ItemDeTransaccionCorrupto(Exception):
    """El ítem guardado no se puede convertir en una Transaccion válida. Es un fallo de los
    datos (500), no de la petición. El mensaje no incluye el contenido del ítem."""


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def sk(fecha: date, id_: str) -> str:
    return f"TX#{fecha.isoformat()}#{id_}"


def prefijo_sk_del_mes(mes: Mes) -> str:
    # Con el guion final, el prefijo termina donde termina el mes: "TX#2026-12-".
    return f"TX#{mes}-"


def a_item(
    usuario_id: str,
    transaccion: Transaccion,
    cadena: CadenaDeUpcasters = CADENA,
    correlation_id: str | None = None,
) -> dict[str, Any]:
    """El ítem completo, siempre en la versión actual de la cadena.

    `correlation_id` es el de la petición que escribe (ADR 0015): no es de la transacción, sino
    del ítem, y solo lo lee el publicador de eventos. Por eso no está en la entidad.
    """
    datos = transaccion.datos
    item: dict[str, Any] = {
        "PK": pk(usuario_id),
        "SK": sk(transaccion.fecha, transaccion.id),
        "tipoEntidad": cadena.tipo_entidad,
        "schemaVersion": cadena.version_actual,
        "version": transaccion.version,
        "creadoEn": _instante_a_texto(transaccion.creado_en),
        "actualizadoEn": _instante_a_texto(transaccion.actualizado_en),
        "id": transaccion.id,
        "fecha": transaccion.fecha.isoformat(),
        "tipo": datos.tipo.value,
        "importeCentimos": datos.importe.centimos,
        "moneda": datos.importe.moneda,
        "categoria": datos.categoria.value,
        "metodoPago": datos.metodo_pago.value,
        "etiquetas": list(datos.etiquetas),
        "origen": transaccion.origen.value,
    }
    if datos.naturaleza_gasto is not None:
        item["naturalezaGasto"] = datos.naturaleza_gasto.value
    if datos.nota is not None:
        item["nota"] = datos.nota
    if transaccion.origen_id is not None:
        item["origenId"] = transaccion.origen_id
    if correlation_id:
        item["correlationId"] = correlation_id
    return item


def desde_item(item: dict[str, Any], cadena: CadenaDeUpcasters = CADENA) -> Transaccion:
    """Pasa el ítem por los upcasters y lo convierte en una Transaccion.

    Cualquier problema (falta un atributo, un tipo inesperado, una regla del dominio que no
    se cumple) es `ItemDeTransaccionCorrupto`.
    """
    try:
        actual = cadena.actualizar(item)
        datos = DatosTransaccion(
            fecha=date.fromisoformat(actual["fecha"]),
            tipo=Tipo(actual["tipo"]),
            importe=Dinero(
                a_entero(actual["importeCentimos"], "importeCentimos"), actual["moneda"]
            ),
            categoria=Categoria(actual["categoria"]),
            metodo_pago=MetodoPago(actual["metodoPago"]),
            naturaleza_gasto=(
                NaturalezaGasto(actual["naturalezaGasto"]) if "naturalezaGasto" in actual else None
            ),
            etiquetas=tuple(actual["etiquetas"]),
            nota=actual.get("nota"),
        )
        transaccion = Transaccion(
            id=actual["id"],
            datos=datos,
            origen=Origen(actual["origen"]),
            version=a_entero(actual["version"], "version"),
            creado_en=_texto_a_instante(actual["creadoEn"]),
            actualizado_en=_texto_a_instante(actual["actualizadoEn"]),
            origen_id=actual.get("origenId"),
        )
        # La SK repite fecha e id: si no coinciden, el ítem es incoherente.
        if actual["SK"] != sk(transaccion.fecha, transaccion.id):
            raise ValueError("La SK no coincide con la fecha y el id.")
        return transaccion
    except (
        KeyError,
        TypeError,
        ValueError,  # incluye TransaccionInvalida, NoEsUnEntero, DineroInvalido y enums
        ErrorDeUpcasters,
    ) as error:
        # Solo el tipo de error, nunca valores: pueden ser importes, notas o fechas. "from None"
        # corta la cadena: si no, logger.exception imprimiría también el error original, con
        # su mensaje ("Invalid isoformat string: '...'") (seguridad, R4).
        raise ItemDeTransaccionCorrupto(
            f"Ítem de transacción no válido ({type(error).__name__})."
        ) from None


def _instante_a_texto(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime(_FORMATO_INSTANTE)


def _texto_a_instante(texto: str) -> datetime:
    return datetime.strptime(texto, _FORMATO_INSTANTE).replace(tzinfo=UTC)
