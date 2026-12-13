"""Traducción entre la entidad Recurrente y su ítem de `finanzas-datos` (docs/modelo-datos.md).

Sin E/S: diccionarios ya deserializados (los números de DynamoDB llegan como Decimal).

Formato del ítem (schemaVersion 2):
    PK = USER#<usuario>, SK = REC#<id>
    GSI1PK = REC#DIA#<dd> (dos cifras), GSI1SK = USER#<usuario>#<id>: el ejecutor busca los
      recurrentes de un día entre todas las personas (ADR 0023)
    tipoEntidad = Recurrente, schemaVersion, version, creadoEn, actualizadoEn
    id, nombre, tipo, importeCentimos, moneda, categoria, metodoPago, diaDelMes, activo
    naturalezaGasto solo en gastos
    etiquetas: lista (vacía si no tiene), desde la versión 2 (mantenimiento 02)
    ultimoMesGenerado (YYYY-MM) y fechaGenerada (YYYY-MM-DD), juntos, solo si ya se generó
      algún mes: los escribe el ejecutor; de su cambio sale `TransaccionSolicitada`
    correlationId: el de la ejecución que marcó (lo usa el publicador, ADR 0015)

Historia del esquema:
    v1 → v2: se añaden las etiquetas; un ítem v1 se lee con la lista vacía.
"""

from datetime import UTC, date, datetime
from typing import Any

from compartido.enteros import a_entero
from compartido.mes import Mes
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.recurrentes.dominio.categoria import Categoria
from contextos.recurrentes.dominio.datos_recurrente import MONEDA, DatosRecurrente
from contextos.recurrentes.dominio.metodo_pago import MetodoPago
from contextos.recurrentes.dominio.naturaleza_gasto import NaturalezaGasto
from contextos.recurrentes.dominio.recurrente import Recurrente
from contextos.recurrentes.dominio.tipo import Tipo

TIPO_ENTIDAD = "Recurrente"


def _v1_a_v2(item: dict[str, Any]) -> dict[str, Any]:
    """v1 no tenía etiquetas: un recurrente de antes no lleva ninguna."""
    item["etiquetas"] = []
    return item


# La versión actual de la forma del ítem y los pasos para llegar a ella (ADR 0006).
CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=2, pasos={1: _v1_a_v2})
PREFIJO_SK = "REC#"

_FORMATO_INSTANTE = "%Y-%m-%dT%H:%M:%SZ"


class ItemDeRecurrenteCorrupto(Exception):
    """El ítem guardado no es un Recurrente válido (500). Sin el contenido del ítem."""


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def sk(id_: str) -> str:
    return f"{PREFIJO_SK}{id_}"


def gsi1pk(dia_del_mes: int) -> str:
    return f"REC#DIA#{dia_del_mes:02d}"


def gsi1sk(usuario_id: str, id_: str) -> str:
    return f"USER#{usuario_id}#{id_}"


def a_item(
    usuario_id: str, recurrente: Recurrente, cadena: CadenaDeUpcasters = CADENA
) -> dict[str, Any]:
    """El ítem completo, siempre en la versión actual de la cadena."""
    datos = recurrente.datos
    item: dict[str, Any] = {
        "PK": pk(usuario_id),
        "SK": sk(recurrente.id),
        "GSI1PK": gsi1pk(datos.dia_del_mes),
        "GSI1SK": gsi1sk(usuario_id, recurrente.id),
        "tipoEntidad": cadena.tipo_entidad,
        "schemaVersion": cadena.version_actual,
        "version": recurrente.version,
        "creadoEn": instante_a_texto(recurrente.creado_en),
        "actualizadoEn": instante_a_texto(recurrente.actualizado_en),
        "id": recurrente.id,
        "nombre": datos.nombre,
        "tipo": datos.tipo.value,
        "importeCentimos": datos.importe_centimos,
        "moneda": MONEDA,
        "categoria": datos.categoria.value,
        "metodoPago": datos.metodo_pago.value,
        "diaDelMes": datos.dia_del_mes,
        "activo": datos.activo,
        "etiquetas": list(datos.etiquetas),
    }
    if datos.naturaleza_gasto is not None:
        item["naturalezaGasto"] = datos.naturaleza_gasto.value
    if recurrente.ultimo_mes_generado is not None and recurrente.ultima_fecha_generada:
        item["ultimoMesGenerado"] = str(recurrente.ultimo_mes_generado)
        item["fechaGenerada"] = recurrente.ultima_fecha_generada.isoformat()
    return item


def desde_item(item: dict[str, Any], cadena: CadenaDeUpcasters = CADENA) -> Recurrente:
    """Pasa el ítem por los upcasters y lo convierte. Cualquier problema: ítem corrupto."""
    try:
        actual = cadena.actualizar(item)
        datos = DatosRecurrente(
            nombre=actual["nombre"],
            tipo=Tipo(actual["tipo"]),
            importe_centimos=a_entero(actual["importeCentimos"], "importeCentimos"),
            categoria=Categoria(actual["categoria"]),
            metodo_pago=MetodoPago(actual["metodoPago"]),
            naturaleza_gasto=(
                NaturalezaGasto(actual["naturalezaGasto"]) if "naturalezaGasto" in actual else None
            ),
            dia_del_mes=a_entero(actual["diaDelMes"], "diaDelMes"),
            activo=actual["activo"],
            etiquetas=tuple(actual["etiquetas"]),
        )
        if actual["moneda"] != MONEDA:
            raise ValueError("Moneda inesperada.")
        recurrente = Recurrente(
            id=actual["id"],
            datos=datos,
            ultimo_mes_generado=(
                Mes.desde_texto(actual["ultimoMesGenerado"])
                if "ultimoMesGenerado" in actual
                else None
            ),
            ultima_fecha_generada=(
                date.fromisoformat(actual["fechaGenerada"]) if "fechaGenerada" in actual else None
            ),
            version=a_entero(actual["version"], "version"),
            creado_en=texto_a_instante(actual["creadoEn"]),
            actualizado_en=texto_a_instante(actual["actualizadoEn"]),
        )
        # Las claves repiten datos: si no coinciden, el ítem es incoherente.
        if actual["SK"] != sk(recurrente.id) or actual["GSI1PK"] != gsi1pk(datos.dia_del_mes):
            raise ValueError("Las claves no coinciden con los datos.")
        return recurrente
    except (KeyError, TypeError, ValueError, ErrorDeUpcasters) as error:
        # Solo el tipo de error, nunca valores (nombres, importes). "from None": sin el original.
        raise ItemDeRecurrenteCorrupto(
            f"Ítem de recurrente no válido ({type(error).__name__})."
        ) from None


def instante_a_texto(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime(_FORMATO_INSTANTE)


def texto_a_instante(texto: str) -> datetime:
    return datetime.strptime(texto, _FORMATO_INSTANTE).replace(tzinfo=UTC)
