"""Traducción entre la entidad Presupuesto y su ítem de `finanzas-datos` (docs/modelo-datos.md).

Sin E/S: diccionarios ya deserializados (los números de DynamoDB llegan como Decimal).

Formato del ítem (schemaVersion 1):
    PK = USER#<usuario>, SK = BUDGET#<categoria>
    tipoEntidad = Presupuesto, schemaVersion, version, creadoEn, actualizadoEn
    categoria, limiteMensualCentimos
La marca del aviso **no** vive aquí, sino en su propio ítem `AVISOPRES#` (ADR 0022).
"""

from datetime import UTC, datetime
from typing import Any

from compartido.enteros import a_entero
from compartido.upcasters import CadenaDeUpcasters, ErrorDeUpcasters
from contextos.presupuestos.dominio.categoria_gasto import CategoriaGasto
from contextos.presupuestos.dominio.presupuesto import Presupuesto

TIPO_ENTIDAD = "Presupuesto"
# La versión actual de la forma del ítem y los pasos para llegar a ella (ADR 0006).
CADENA = CadenaDeUpcasters(TIPO_ENTIDAD, version_actual=1, pasos={})
PREFIJO_SK = "BUDGET#"

_FORMATO_INSTANTE = "%Y-%m-%dT%H:%M:%SZ"


class ItemDePresupuestoCorrupto(Exception):
    """El ítem guardado no es un Presupuesto válido (500). Sin el contenido del ítem."""


def pk(usuario_id: str) -> str:
    return f"USER#{usuario_id}"


def sk(categoria: CategoriaGasto) -> str:
    return f"{PREFIJO_SK}{categoria.value}"


def a_item(
    usuario_id: str, presupuesto: Presupuesto, cadena: CadenaDeUpcasters = CADENA
) -> dict[str, Any]:
    """El ítem completo, siempre en la versión actual de la cadena."""
    return {
        "PK": pk(usuario_id),
        "SK": sk(presupuesto.categoria),
        "tipoEntidad": cadena.tipo_entidad,
        "schemaVersion": cadena.version_actual,
        "version": presupuesto.version,
        "creadoEn": _instante_a_texto(presupuesto.creado_en),
        "actualizadoEn": _instante_a_texto(presupuesto.actualizado_en),
        "categoria": presupuesto.categoria.value,
        "limiteMensualCentimos": presupuesto.limite_centimos,
    }


def desde_item(item: dict[str, Any], cadena: CadenaDeUpcasters = CADENA) -> Presupuesto:
    """Pasa el ítem por los upcasters y lo convierte. Cualquier problema: ítem corrupto."""
    try:
        actual = cadena.actualizar(item)
        presupuesto = Presupuesto(
            categoria=CategoriaGasto(actual["categoria"]),
            limite_centimos=a_entero(actual["limiteMensualCentimos"], "limiteMensualCentimos"),
            version=a_entero(actual["version"], "version"),
            creado_en=_texto_a_instante(actual["creadoEn"]),
            actualizado_en=_texto_a_instante(actual["actualizadoEn"]),
        )
        # La SK repite la categoría: si no coinciden, el ítem es incoherente.
        if actual["SK"] != sk(presupuesto.categoria):
            raise ValueError("La SK no coincide con la categoría.")
        return presupuesto
    except (KeyError, TypeError, ValueError, ErrorDeUpcasters) as error:
        # Solo el tipo de error, nunca valores (importes). "from None": sin el error original.
        raise ItemDePresupuestoCorrupto(
            f"Ítem de presupuesto no válido ({type(error).__name__})."
        ) from None


def _instante_a_texto(instante: datetime) -> str:
    return instante.astimezone(UTC).strftime(_FORMATO_INSTANTE)


def _texto_a_instante(texto: str) -> datetime:
    return datetime.strptime(texto, _FORMATO_INSTANTE).replace(tzinfo=UTC)
