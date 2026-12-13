"""Traducción entre la entidad Ticket y su ítem de `finanzas-datos` (docs/modelo-datos.md).

Sin E/S: diccionarios ya deserializados (los números de DynamoDB llegan como Decimal).

Formato del ítem (schemaVersion 1):
    PK = USER#<usuario>, SK = RECEIPT#<id>
    tipoEntidad = Ticket, schemaVersion, version, creadoEn, actualizadoEn, expiraEn (TTL)
    id, estado
    datosExtraidos: mapa con fecha (YYYY-MM-DD), importeCentimos, categoria, metodoPago y
      comercio, cada uno solo si se leyó. Ausente en PROCESANDO y FALLIDO.
La clave de la foto no se guarda: se calcula (`clave_de_foto`).
"""

from datetime import UTC, date, datetime
from typing import Any

from compartido.enteros import a_entero
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.tickets.dominio.categoria import CategoriaGasto
from contextos.tickets.dominio.datos_extraidos import DatosExtraidos
from contextos.tickets.dominio.metodo_pago import MetodoPagoDeTicket
from contextos.tickets.dominio.ticket import Estado, Ticket

TIPO_ENTIDAD = "Ticket"
CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=1, pasos={})
PREFIJO_SK = "RECEIPT#"
PREFIJO_CUPO = "RECEIPTQUOTA#"
TIPO_CUPO = "CupoDeFotos"

_FORMATO_INSTANTE = "%Y-%m-%dT%H:%M:%SZ"


class ItemDeTicketCorrupto(Exception):
    """El ítem guardado no es un Ticket válido (500). Sin el contenido del ítem."""


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def sk(id_: str) -> str:
    return f"{PREFIJO_SK}{id_}"


def sk_cupo(dia: date) -> str:
    return f"{PREFIJO_CUPO}{dia.isoformat()}"


def a_item(usuario_id: str, ticket: Ticket, cadena: CadenaDeUpcasters = CADENA) -> dict[str, Any]:
    """El ítem completo, siempre en la versión actual de la cadena."""
    item: dict[str, Any] = {
        "PK": pk(usuario_id),
        "SK": sk(ticket.id),
        "tipoEntidad": cadena.tipo_entidad,
        "schemaVersion": cadena.version_actual,
        "version": ticket.version,
        "creadoEn": _instante(ticket.creado_en),
        "actualizadoEn": _instante(ticket.actualizado_en),
        "expiraEn": ticket.expira_en,
        "id": ticket.id,
        "estado": ticket.estado.value,
    }
    if ticket.datos_extraidos is not None:
        item["datosExtraidos"] = _datos_a_mapa(ticket.datos_extraidos)
    return item


def desde_item(item: dict[str, Any], cadena: CadenaDeUpcasters = CADENA) -> Ticket:
    """Pasa el ítem por los upcasters y lo convierte. Cualquier problema: ítem corrupto."""
    try:
        actual = cadena.actualizar(item)
        datos = actual.get("datosExtraidos")
        return Ticket(
            id=actual["id"],
            estado=Estado(actual["estado"]),
            datos_extraidos=None if datos is None else _datos_desde_mapa(datos),
            version=a_entero(actual["version"], "version"),
            creado_en=_leer_instante(actual["creadoEn"]),
            actualizado_en=_leer_instante(actual["actualizadoEn"]),
        )
    except (ErrorDeUpcasters, KeyError, ValueError, TypeError) as error:
        raise ItemDeTicketCorrupto(f"Ticket no válido ({type(error).__name__}).") from None


def _datos_a_mapa(datos: DatosExtraidos) -> dict[str, Any]:
    mapa: dict[str, Any] = {
        "fecha": None if datos.fecha is None else datos.fecha.isoformat(),
        "importeCentimos": datos.importe_centimos,
        "categoria": None if datos.categoria is None else datos.categoria.value,
        "metodoPago": None if datos.metodo_pago is None else datos.metodo_pago.value,
        "comercio": datos.comercio,
    }
    return {k: v for k, v in mapa.items() if v is not None}


def _datos_desde_mapa(mapa: dict[str, Any]) -> DatosExtraidos:
    return DatosExtraidos(
        fecha=date.fromisoformat(mapa["fecha"]) if "fecha" in mapa else None,
        importe_centimos=(
            a_entero(mapa["importeCentimos"], "importeCentimos")
            if "importeCentimos" in mapa
            else None
        ),
        categoria=CategoriaGasto(mapa["categoria"]) if "categoria" in mapa else None,
        metodo_pago=MetodoPagoDeTicket(mapa["metodoPago"]) if "metodoPago" in mapa else None,
        comercio=mapa.get("comercio"),
    )


def _instante(momento: datetime) -> str:
    return momento.astimezone(UTC).strftime(_FORMATO_INSTANTE)


def _leer_instante(texto: object) -> datetime:
    return datetime.strptime(str(texto), _FORMATO_INSTANTE).replace(tzinfo=UTC)
